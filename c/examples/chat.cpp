// CAV Runtime from C++: make a model ready and stream its answer.
//
//   chat_cpp <data dir> [model] [prompt]
//
// SPDX-License-Identifier: Apache-2.0
#include <iostream>
#include <string>

#include "cav_runtime.hpp"

// A JSON string literal of `s`.
static std::string quote(const std::string& s) {
  std::string out = "\"";
  for (char c : s) {
    if (c == '"' || c == '\\') {
      out += '\\';
      out += c;
    } else if (static_cast<unsigned char>(c) < 0x20) {
      out += ' ';
    } else {
      out += c;
    }
  }
  return out + "\"";
}

int main(int argc, char** argv) {
  if (argc < 2) {
    std::cerr << "usage: " << argv[0] << " <data dir> [model] [prompt]\n";
    return 2;
  }
  const std::string dir = argv[1];
  try {
    std::cout << "runtime " << cav::Runtime::version() << "\n";
    cav::Runtime rt("{\"data_dir\": " + quote(dir) + ", \"source\": " + quote(dir + "/source") +
                    ", \"catalog\": " + quote(cav::kDefaultCatalog) + "}");
    std::cout << "device: " << rt.device_info().substr(0, 200) << "\n";
    if (argc > 2) {
      const std::string model = argv[2];
      const std::string prompt = argc > 3 ? argv[3] : "Say hello.";
      std::cout << "ready: " << rt.ensure(model) << "\n";
      rt.chat_stream(model,
                     "{\"messages\": [{\"role\": \"user\", \"content\": " + quote(prompt) + "}], \"max_tokens\": 32}",
                     [](std::string_view piece) {
                       std::cout << piece << std::flush;
                       return true;
                     });
      std::cout << "\n";
    }
    try {
      rt.ensure("no-such-model-anywhere");
    } catch (const cav::Error& e) {
      std::cout << "errors work: " << e.code() << "\n";
    }
  } catch (const cav::Error& e) {
    std::cerr << "error " << e.code() << ": " << e.what() << "\n";
    return 1;
  }
  return 0;
}
