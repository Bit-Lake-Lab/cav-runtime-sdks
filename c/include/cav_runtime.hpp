// CAV Runtime for C++17: a header-only wrapper of the C API in cavs_mesh.h.
//
// Every request and result is UTF-8 JSON, as in the C API; pass the strings to the JSON
// library you already use. Errors throw cav::Error. A Runtime may be called from several
// threads at once; destroying it while calls are in flight is not allowed.
//
//   cav::Runtime rt(R"({"data_dir": "/tmp/cav", "source": "/tmp/cav/source",
//                       "catalog": "https://cavchat-api.bitlakelab.com/v1/models/catalog"})");
//   rt.ensure("smollm-135m");
//   rt.chat_stream("smollm-135m", R"({"messages": [{"role": "user", "content": "Hi"}]})",
//                  [](std::string_view piece) { std::cout << piece; return true; });
//
// SPDX-License-Identifier: Apache-2.0
#ifndef CAV_RUNTIME_HPP
#define CAV_RUNTIME_HPP

#include <exception>
#include <functional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>

#include "cavs_mesh.h"

namespace cav {

/// The model catalog Bit Lake Lab's apps use (models from Ollama and Hugging Face,
/// converted on the device).
inline constexpr const char* kDefaultCatalog = "https://cavchat-api.bitlakelab.com/v1/models/catalog";

/// A call the runtime refused or that failed. `code()` is the runtime's code
/// ("MESH-E-NO-SPACE", "MESH-E-CANCELLED"...); `json()` the whole error it returned.
class Error : public std::runtime_error {
 public:
  explicit Error(std::string json)
      : std::runtime_error(field(json, "message").empty() ? json : field(json, "message")),
        json_(std::move(json)),
        code_(field(json_, "code").empty() ? "MESH-E-UNKNOWN" : field(json_, "code")) {}

  const std::string& code() const noexcept { return code_; }
  const std::string& json() const noexcept { return json_; }

 private:
  // The string value of "key" in the runtime's flat error object, unescaped enough for
  // messages ({"error": {"message": "...", "type": "...", "code": "..."}}).
  static std::string field(const std::string& json, const char* key) {
    const std::string needle = std::string("\"") + key + "\"";
    auto at = json.find(needle);
    if (at == std::string::npos) return {};
    at = json.find('"', json.find(':', at + needle.size()));
    if (at == std::string::npos) return {};
    std::string out;
    for (auto i = at + 1; i < json.size(); ++i) {
      char c = json[i];
      if (c == '\\' && i + 1 < json.size()) {
        char n = json[++i];
        out += n == 'n' ? '\n' : n == 't' ? '\t' : n;
      } else if (c == '"') {
        break;
      } else {
        out += c;
      }
    }
    return out;
  }

  std::string json_;
  std::string code_;
};

namespace detail {

inline std::string take(char* s) {
  std::string out = s ? s : "";
  cavs_mesh_free_string(s);
  return out;
}

inline std::string check(char* result, char* err) {
  if (!result) throw Error(err ? take(err) : std::string("{\"error\":{\"message\":\"the runtime failed\"}}"));
  return take(result);
}

// Carries a C++ callback through the C API's `void *user`, and the exception it threw.
template <class Fn>
struct Callback {
  Fn& fn;
  std::exception_ptr failure;

  static int call(const char* text, void* user) {
    auto* self = static_cast<Callback*>(user);
    try {
      return self->fn(std::string_view(text ? text : "")) ? 1 : 0;
    } catch (...) {
      self->failure = std::current_exception();
      return 0;
    }
  }
};

}  // namespace detail

class Runtime {
 public:
  /// Opens the runtime with a JSON configuration: {"data_dir", "source", "catalog", ...}
  /// (see cavs_mesh_open in cavs_mesh.h).
  explicit Runtime(const std::string& config) {
    char* err = nullptr;
    mesh_ = cavs_mesh_open(config.c_str(), &err);
    if (!mesh_) throw Error(detail::take(err));
  }

  Runtime(const Runtime&) = delete;
  Runtime& operator=(const Runtime&) = delete;
  Runtime(Runtime&& other) noexcept : mesh_(std::exchange(other.mesh_, nullptr)) {}
  Runtime& operator=(Runtime&& other) noexcept {
    if (this != &other) {
      close();
      mesh_ = std::exchange(other.mesh_, nullptr);
    }
    return *this;
  }
  ~Runtime() { close(); }

  /// Frees the runtime. Safe to call twice.
  void close() noexcept {
    if (mesh_) cavs_mesh_close(std::exchange(mesh_, nullptr));
  }

  /// The runtime library's version, such as "0.11.0".
  static std::string version() { return cavs_mesh_version(); }

  /// The C handle, for calls this wrapper does not cover.
  CavsMesh* handle() const noexcept { return mesh_; }

  /// Makes `model` ready; `on_event` receives each progress event (JSON) and returns
  /// false to stop, which throws Error with code MESH-E-CANCELLED.
  std::string ensure(const std::string& model, const std::string& options = "{}",
                     std::function<bool(std::string_view)> on_event = {}) {
    char* err = nullptr;
    if (!on_event) {
      return detail::check(cavs_mesh_ensure_progress(mesh(), model.c_str(), options.c_str(), nullptr, nullptr, &err), err);
    }
    detail::Callback<std::function<bool(std::string_view)>> cb{on_event, nullptr};
    char* result = cavs_mesh_ensure_progress(mesh(), model.c_str(), options.c_str(), &decltype(cb)::call, &cb, &err);
    if (cb.failure) {
      if (result) cavs_mesh_free_string(result);
      if (err) cavs_mesh_free_string(err);
      std::rethrow_exception(cb.failure);
    }
    return detail::check(result, err);
  }

  /// An OpenAI chat request -> an OpenAI chat response.
  std::string chat(const std::string& model, const std::string& request) {
    char* err = nullptr;
    return detail::check(cavs_mesh_chat(mesh(), model.c_str(), request.c_str(), &err), err);
  }

  /// As chat, with the answer handed to `on_text` piece by piece; return false to stop
  /// (finish_reason "cancelled"). Returns the whole response.
  std::string chat_stream(const std::string& model, const std::string& request,
                          std::function<bool(std::string_view)> on_text) {
    char* err = nullptr;
    detail::Callback<std::function<bool(std::string_view)>> cb{on_text, nullptr};
    char* result = cavs_mesh_chat_stream(mesh(), model.c_str(), request.c_str(), &decltype(cb)::call, &cb, &err);
    if (cb.failure) {
      if (result) cavs_mesh_free_string(result);
      if (err) cavs_mesh_free_string(err);
      std::rethrow_exception(cb.failure);
    }
    return detail::check(result, err);
  }

  std::string chat_or_escalate(const std::string& local, const std::string& remote, const std::string& request,
                               float threshold = 0.5f) {
    char* err = nullptr;
    return detail::check(
        cavs_mesh_chat_or_escalate(mesh(), local.c_str(), remote.c_str(), request.c_str(), threshold, &err), err);
  }

  std::string sources_catalog() { return call0(&cavs_mesh_sources_catalog); }
  std::string catalog() { return call0(&cavs_mesh_catalog); }
  std::string installed() { return call0(&cavs_mesh_installed); }
  std::string device_info() { return call0(&cavs_mesh_device_info); }
  std::string license(const std::string& id) { return call1(&cavs_mesh_license, id); }
  std::string read_file(const std::string& key) { return call1(&cavs_mesh_read_file, key); }
  std::string remove(const std::string& model) { return call1(&cavs_mesh_remove, model); }
  std::string unload(const std::string& model) { return call1(&cavs_mesh_unload, model); }
  std::string reset_session(const std::string& session) { return call1(&cavs_mesh_session_reset, session); }
  std::string embed(const std::string& model, const std::string& request) { return call2(&cavs_mesh_embed, model, request); }
  std::string transcribe(const std::string& model, const std::string& request) {
    return call2(&cavs_mesh_transcribe, model, request);
  }
  std::string speak(const std::string& model, const std::string& request) { return call2(&cavs_mesh_speak, model, request); }
  std::string segment(const std::string& model, const std::string& request) {
    return call2(&cavs_mesh_segment, model, request);
  }
  /// Typed decisions: a probability for every option, and no text generated.
  std::string decide(const std::string& model, const std::string& request) {
    return call2(&cavs_mesh_decide, model, request);
  }
  std::string infer(const std::string& model, const std::string& inputs) { return call2(&cavs_mesh_infer, model, inputs); }

 private:
  CavsMesh* mesh() const {
    if (!mesh_) throw Error("{\"error\":{\"message\":\"the runtime is closed\",\"code\":\"MESH-E-INVALID\"}}");
    return mesh_;
  }
  std::string call0(char* (*fn)(CavsMesh*, char**)) {
    char* err = nullptr;
    return detail::check(fn(mesh(), &err), err);
  }
  std::string call1(char* (*fn)(CavsMesh*, const char*, char**), const std::string& a) {
    char* err = nullptr;
    return detail::check(fn(mesh(), a.c_str(), &err), err);
  }
  std::string call2(char* (*fn)(CavsMesh*, const char*, const char*, char**), const std::string& a,
                    const std::string& b) {
    char* err = nullptr;
    return detail::check(fn(mesh(), a.c_str(), b.c_str(), &err), err);
  }

  CavsMesh* mesh_ = nullptr;
};

}  // namespace cav

#endif  // CAV_RUNTIME_HPP
