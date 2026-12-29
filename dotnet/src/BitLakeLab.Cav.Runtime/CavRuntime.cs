using System.Runtime.CompilerServices;
using System.Runtime.ExceptionServices;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json.Nodes;
using System.Threading.Channels;

namespace BitLakeLab.Cav.Runtime;

/// <summary>How <see cref="CavRuntime"/> is opened. The defaults keep models in
/// <see cref="CavRuntime.DefaultDataDirectory"/> and take them from <see cref="CavRuntime.DefaultCatalog"/>.</summary>
public sealed record CavRuntimeOptions
{
    /// <summary>Where models are cached.</summary>
    public string? DataDirectory { get; init; }
    /// <summary>A catalog v5 (URL, file:// URL or path); null for none.</summary>
    public string? Catalog { get; init; } = CavRuntime.DefaultCatalog;
    /// <summary>A CAVS DB model source: a server's URL, https://host/r/&lt;repo&gt;, a static export's
    /// URL or a directory. Null: models come from <see cref="Catalog"/> only.</summary>
    public string? Source { get; init; }
    /// <summary>Bearer token for <see cref="Source"/>.</summary>
    public string? Token { get; init; }
    /// <summary>Trust rules a model must meet, such as "signed-by &lt;hex key&gt;".</summary>
    public IReadOnlyList<string>? Requires { get; init; }
    /// <summary>A gateway <see cref="CavRuntime.ChatOrEscalateAsync"/> hands questions to.</summary>
    public string? Gateway { get; init; }
    /// <summary>Bearer token for <see cref="Gateway"/>.</summary>
    public string? GatewayToken { get; init; }
    /// <summary>More configuration keys, passed to the runtime as they are.</summary>
    public IReadOnlyDictionary<string, JsonNode?>? Config { get; init; }
}

/// <summary>How <see cref="CavRuntime.EnsureAsync"/> makes a model ready.</summary>
public sealed record EnsureOptions
{
    /// <summary>Install the catalog's later version when there is one.</summary>
    public bool Update { get; init; }
    /// <summary>"cpu", "gpu" or "auto".</summary>
    public string? Device { get; init; }
    /// <summary>CPU threads.</summary>
    public int? Threads { get; init; }
    /// <summary>Context length, in positions.</summary>
    public int? Context { get; init; }
    /// <summary>An engine by name ("native", "llama"...).</summary>
    public string? Engine { get; init; }
    /// <summary>More options, passed to the runtime as they are.</summary>
    public IReadOnlyDictionary<string, JsonNode?>? Options { get; init; }
    /// <summary>Receives events such as {"model", "phase": "download", "done", "total"}; return
    /// false to stop (the call then throws a <see cref="CavRuntimeException"/> whose
    /// <see cref="CavRuntimeException.IsCancelled"/> is true; what was downloaded stays).</summary>
    public Func<JsonObject, bool>? OnProgress { get; init; }
}

/// <summary>
/// An open runtime: models made ready on this machine and run on its CPU or GPU.
/// <code>
/// using var rt = new CavRuntime();
/// await rt.EnsureAsync("smollm-135m");
/// var reply = await rt.ChatAsync("smollm-135m", CavRuntime.ChatRequest(CavRuntime.Message("user", "Hello!")));
/// Console.WriteLine(reply["choices"]![0]!["message"]!["content"]);
/// </code>
/// Calls may come from several threads at once; each runs on a thread of its own.
/// <see cref="Dispose"/> waits for the calls in flight and refuses those after it.
/// </summary>
public sealed class CavRuntime : IDisposable
{
    /// <summary>The model catalog Bit Lake Lab's apps use. With it, a model is named by its
    /// catalog id ("smollm-135m", "gemma-3-1b-it"...): the runtime downloads it from its publisher
    /// (Ollama, Hugging Face), checks it, converts it on this machine and caches it.</summary>
    public const string DefaultCatalog = "https://cavchat-api.bitlakelab.com/v1/models/catalog";

    /// <summary>This SDK's version.</summary>
    public const string Version = "0.3.2";

    /// <summary>The version of the runtime library this package loads (for instance 0.9.22).</summary>
    public static string RuntimeVersion
    {
        get
        {
            Native.EnsureResolver();
            return Marshal.PtrToStringUTF8(Native.cavs_mesh_version()) ?? "";
        }
    }

    /// <summary>Where models are kept unless the options say otherwise: cav-runtime in the
    /// user's cache folder.</summary>
    public static string DefaultDataDirectory
    {
        get
        {
            var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string baseDir;
            if (OperatingSystem.IsWindows())
                baseDir = Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.Combine(home, "AppData", "Local");
            else if (OperatingSystem.IsMacOS())
                baseDir = Path.Combine(home, "Library", "Caches");
            else
                baseDir = Environment.GetEnvironmentVariable("XDG_CACHE_HOME") is { Length: > 0 } x ? x : Path.Combine(home, ".cache");
            return Path.Combine(baseDir, "cav-runtime");
        }
    }

    /// <summary>One chat message.</summary>
    public static JsonObject Message(string role, string content) => new() { ["role"] = role, ["content"] = content };

    /// <summary>An OpenAI chat request with these messages; add other fields to it as needed
    /// (<c>request["max_tokens"] = 64</c>).</summary>
    public static JsonObject ChatRequest(params JsonObject[] messages) =>
        new() { ["messages"] = new JsonArray(messages.Select(m => (JsonNode?)m.DeepClone()).ToArray()) };

    /// <summary>The configuration the runtime was opened with.</summary>
    public JsonObject Config { get; }

    private IntPtr _handle;
    private int _active;
    private readonly object _gate = new();
    private readonly bool _catalogOnly;

    /// <summary>Opens a runtime. One data directory serves one runtime at a time.</summary>
    public CavRuntime(CavRuntimeOptions? options = null)
    {
        options ??= new CavRuntimeOptions();
        Native.EnsureResolver();
        var root = options.DataDirectory ?? DefaultDataDirectory;
        var source = options.Source;
        if (source is null)
        {
            // The runtime needs a CAVS DB source; with none, an empty folder stands in, and
            // models come from the catalog alone.
            source = Path.Combine(root, "source");
            Directory.CreateDirectory(source);
        }
        else
        {
            Directory.CreateDirectory(root);
        }
        _catalogOnly = options.Source is null;
        var cfg = new JsonObject { ["data_dir"] = root, ["source"] = source };
        if (options.Catalog is not null) cfg["catalog"] = options.Catalog;
        if (options.Token is not null) cfg["cavs_token"] = options.Token;
        if (options.Requires is { Count: > 0 }) cfg["requires"] = new JsonArray(options.Requires.Select(r => (JsonNode?)r).ToArray());
        if (options.Gateway is not null) cfg["gateway"] = options.Gateway;
        if (options.GatewayToken is not null) cfg["gateway_token"] = options.GatewayToken;
        if (options.Config is not null)
            foreach (var (k, v) in options.Config) cfg[k] = v?.DeepClone();
        Config = cfg;
        var handle = Native.cavs_mesh_open(cfg.ToJsonString(), out var err);
        if (handle == IntPtr.Zero) throw CavRuntimeException.FromJson(Native.Take(err));
        _handle = handle;
    }

    /// <summary>Frees the runtime once the calls in flight have returned. Calling it twice is fine.</summary>
    public void Dispose()
    {
        IntPtr handle;
        lock (_gate)
        {
            handle = _handle;
            _handle = IntPtr.Zero;
            while (_active > 0) Monitor.Wait(_gate);
        }
        if (handle != IntPtr.Zero) Native.cavs_mesh_close(handle);
        GC.SuppressFinalize(this);
    }

    /// <summary>Frees the runtime if it was not disposed.</summary>
    ~CavRuntime()
    {
        if (_handle != IntPtr.Zero) Native.cavs_mesh_close(_handle);
    }

    /// <summary>True once the runtime is disposed.</summary>
    public bool IsDisposed
    {
        get { lock (_gate) return _handle == IntPtr.Zero; }
    }

    // ---- calls --------------------------------------------------------------------

    private delegate IntPtr Call(IntPtr handle, out IntPtr err);

    private IntPtr Begin()
    {
        lock (_gate)
        {
            if (_handle == IntPtr.Zero) throw new CavRuntimeException("MESH-E-INVALID", "the runtime is closed");
            _active++;
            return _handle;
        }
    }

    private void End()
    {
        lock (_gate)
        {
            _active--;
            Monitor.PulseAll(_gate);
        }
    }

    /// <summary>Runs one C call on a thread of its own and parses what it returns.</summary>
    private Task<JsonObject> RunAsync(Call call)
    {
        IntPtr handle;
        try { handle = Begin(); }
        catch (CavRuntimeException e) { return Task.FromException<JsonObject>(e); }
        return Task.Factory.StartNew(() =>
        {
            try
            {
                var p = call(handle, out var err);
                if (p == IntPtr.Zero) throw CavRuntimeException.FromJson(Native.Take(err));
                var text = Native.Take(p) ?? "{}";
                return JsonNode.Parse(text) as JsonObject ?? new JsonObject();
            }
            finally
            {
                End();
            }
        }, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
    }

    /// <summary>A call that takes the C callback: <paramref name="handler"/> gets each piece and
    /// returns false to stop; cancelling <paramref name="ct"/> stops the call too.</summary>
    private async Task<JsonObject> StreamAsync(Func<byte[], bool> handler, CancellationToken ct,
        Func<IntPtr, IntPtr, (IntPtr Result, IntPtr Err)> call)
    {
        var state = new CallbackState(handler);
        var gc = GCHandle.Alloc(state);
        try
        {
            using var reg = ct.Register(() => state.Cancelled = true);
            var user = GCHandle.ToIntPtr(gc);
            var result = await RunAsync((IntPtr h, out IntPtr err) =>
            {
                var (p, e) = call(h, user);
                err = e;
                return p;
            }).ConfigureAwait(false);
            state.Failure?.Throw();
            return result;
        }
        catch (CavRuntimeException) when (state.Failure is not null)
        {
            state.Failure.Throw();
            throw;
        }
        finally
        {
            gc.Free();
        }
    }

    // ---- models -------------------------------------------------------------------

    /// <summary>The catalog set in the options, checked against its signing key, with what is
    /// installed, what has an update and what this runtime cannot run.</summary>
    public Task<JsonObject> SourcesCatalogAsync() => RunAsync(Native.cavs_mesh_sources_catalog);

    /// <summary>What the CAVS DB source offers, each model at its latest version.</summary>
    public Task<JsonObject> CatalogAsync() => RunAsync(Native.cavs_mesh_catalog);

    /// <summary>The licence of a catalog model, as its publisher writes it.</summary>
    public async Task<string?> LicenseAsync(string modelId) =>
        (await RunAsync((IntPtr h, out IntPtr e) => Native.cavs_mesh_license(h, modelId, out e)).ConfigureAwait(false))["text"]?.GetValue<string>();

    /// <summary>A file the source publishes beside its models: {"key", "bytes", "text"}, or "data"
    /// (base64) for anything that is not UTF-8.</summary>
    public Task<JsonObject> ReadFileAsync(string key) => RunAsync((IntPtr h, out IntPtr e) => Native.cavs_mesh_read_file(h, key, out e));

    /// <summary>Makes <paramref name="model"/> ready: downloads what is missing, checks it, converts
    /// it, loads it. Cancelling <paramref name="ct"/> stops it, as OnProgress returning false does.</summary>
    public async Task<JsonObject> EnsureAsync(string model, EnsureOptions? options = null, CancellationToken ct = default)
    {
        options ??= new EnsureOptions();
        var opts = new JsonObject();
        if (options.Options is not null)
            foreach (var (k, v) in options.Options) opts[k] = v?.DeepClone();
        if (options.Device is not null) opts["device"] = options.Device;
        if (options.Threads is { } threads) opts["threads"] = threads;
        if (options.Context is { } context) opts["context"] = context;
        if (options.Engine is not null) opts["engine"] = options.Engine;
        if (options.Update) opts["update"] = true;
        var text = opts.ToJsonString();
        var onProgress = options.OnProgress;
        try
        {
            return await StreamAsync(bytes =>
            {
                if (onProgress is null) return true;
                return onProgress(JsonNode.Parse(bytes) as JsonObject ?? new JsonObject());
            }, ct, (h, user) =>
            {
                var p = Callbacks.EnsureProgress(h, model, text, user, out var err);
                return (p, err);
            }).ConfigureAwait(false);
        }
        catch (CavRuntimeException e) when (e.Code == "MESH-E-NOT-FOUND" && _catalogOnly)
        {
            throw new CavRuntimeException(e.Code, $"'{model}' is not in the catalog", e.Type);
        }
    }

    /// <summary>The models on this machine and the bytes the cache takes.</summary>
    public Task<JsonObject> InstalledAsync() => RunAsync(Native.cavs_mesh_installed);

    /// <summary>Unloads the model and deletes what of it no other model shares: {"removed", "bytes_freed"}.</summary>
    public Task<JsonObject> RemoveAsync(string model) => RunAsync((IntPtr h, out IntPtr e) => Native.cavs_mesh_remove(h, model, out e));

    /// <summary>Frees the model's memory; its files stay.</summary>
    public Task<JsonObject> UnloadAsync(string model) => RunAsync((IntPtr h, out IntPtr e) => Native.cavs_mesh_unload(h, model, out e));

    /// <summary>The runtime's version and engines, and this machine's CPU, GPUs and memory.</summary>
    public Task<JsonObject> DeviceInfoAsync() => RunAsync(Native.cavs_mesh_device_info);

    // ---- running models -----------------------------------------------------------

    /// <summary>Answers an OpenAI chat request (see <see cref="ChatRequest"/>) and returns an OpenAI
    /// chat response, with the runtime's timings under "mesh".</summary>
    /// <param name="model">The model, by catalog id.</param>
    /// <param name="request">The request.</param>
    /// <param name="onText">Receives the answer piece by piece (whole characters) as the model writes
    /// it; return false to stop (finish_reason is then "cancelled").</param>
    /// <param name="ct">Stops the model, as onText returning false does.</param>
    public Task<JsonObject> ChatAsync(string model, JsonObject request, Func<string, bool>? onText = null, CancellationToken ct = default)
    {
        var text = request.ToJsonString();
        var decoder = Encoding.UTF8.GetDecoder();
        return StreamAsync(bytes =>
        {
            if (onText is null) return true;
            var chars = new char[decoder.GetCharCount(bytes, flush: false)];
            decoder.GetChars(bytes, chars, flush: false);
            return chars.Length == 0 || onText(new string(chars));
        }, ct, (h, user) =>
        {
            var p = Callbacks.ChatStream(h, model, text, user, out var err);
            return (p, err);
        });
    }

    /// <summary>The answer's text as the model writes it. Leaving the loop early stops the model.</summary>
    public async IAsyncEnumerable<string> ChatStreamAsync(string model, JsonObject request,
        [EnumeratorCancellation] CancellationToken ct = default)
    {
        var channel = Channel.CreateUnbounded<string>(new UnboundedChannelOptions { SingleReader = true });
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(ct);
        var run = ChatAsync(model, request, piece => channel.Writer.TryWrite(piece), stop.Token);
        _ = run.ContinueWith(t => channel.Writer.TryComplete(t.Exception?.InnerException), TaskScheduler.Default);
        try
        {
            await foreach (var piece in channel.Reader.ReadAllAsync(CancellationToken.None).ConfigureAwait(false))
                yield return piece;
        }
        finally
        {
            stop.Cancel();
            try { await run.ConfigureAwait(false); } catch (CavRuntimeException) { }
        }
        ct.ThrowIfCancellationRequested();
    }

    /// <summary>Answers with the local model, or with remote on the gateway when the local answer's
    /// confidence is below threshold.</summary>
    public Task<JsonObject> ChatOrEscalateAsync(string local, string remote, JsonObject request, float threshold = 0.5f)
    {
        var text = request.ToJsonString();
        return RunAsync((IntPtr h, out IntPtr e) => Native.cavs_mesh_chat_or_escalate(h, local, remote, text, threshold, out e));
    }

    /// <summary>Forgets the context a chat session kept.</summary>
    public async Task<bool> ResetSessionAsync(string session) =>
        (await RunAsync((IntPtr h, out IntPtr e) => Native.cavs_mesh_session_reset(h, session, out e)).ConfigureAwait(false))["reset"]?.GetValue<bool>() ?? false;

    /// <summary>Embeddings for an OpenAI embeddings request ({"input": ...}).</summary>
    public Task<JsonObject> EmbedAsync(string model, JsonObject request) => With(model, request, Native.cavs_mesh_embed);

    /// <summary>Speech to text: {"audio": {"data": "&lt;base64 WAV&gt;"}, "timestamps": true}.</summary>
    public Task<JsonObject> TranscribeAsync(string model, JsonObject request) => With(model, request, Native.cavs_mesh_transcribe);

    /// <summary>Text to speech: {"audio": {"data": "&lt;base64 WAV&gt;", "sample_rate"}, "voices"}.</summary>
    public Task<JsonObject> SpeakAsync(string model, string text, string? voice = null, double speed = 1.0)
    {
        var body = new JsonObject { ["input"] = text, ["speed"] = speed };
        if (voice is not null) body["voice"] = voice;
        return With(model, body, Native.cavs_mesh_speak);
    }

    /// <summary>Interactive segmentation: an image and the points or strokes on it.</summary>
    public Task<JsonObject> SegmentAsync(string model, JsonObject request) => With(model, request, Native.cavs_mesh_segment);

    /// <summary>
    /// Typed decisions: a probability for every option, and no text generated.
    /// {"state": "I was charged twice.", "questions": {"team": {"type": "choice", "criteria": ["billing", "shipping"]}}}
    /// answers {"answers": {"team": {"choice": "billing", "probabilities": {...}, "confidence": 0.9}}}.
    /// A question's type is choice, noul (yes or no) or score. For decision models and chat models.
    /// </summary>
    public Task<JsonObject> DecideAsync(string model, JsonObject request) => With(model, request, Native.cavs_mesh_decide);

    /// <summary>Runs a tensor model (ONNX): {"x": {"dtype": "f32", "shape": [...], "data": [...]}}.</summary>
    public Task<JsonObject> InferAsync(string model, JsonObject inputs) => With(model, inputs, Native.cavs_mesh_infer);

    private delegate IntPtr ModelCall(IntPtr mesh, string model, string request, out IntPtr err);

    private Task<JsonObject> With(string model, JsonObject request, ModelCall fn)
    {
        var text = request.ToJsonString();
        return RunAsync((IntPtr h, out IntPtr e) => fn(h, model, text, out e));
    }
}

/// <summary>What the C callback reaches through its user pointer.</summary>
internal sealed class CallbackState(Func<byte[], bool> handler)
{
    public readonly Func<byte[], bool> Handler = handler;
    public volatile bool Cancelled;
    public ExceptionDispatchInfo? Failure;
}

/// <summary>The one C callback, and the calls that pass it.</summary>
internal static unsafe class Callbacks
{
    internal static IntPtr EnsureProgress(IntPtr h, string model, string options, IntPtr user, out IntPtr err) =>
        Native.cavs_mesh_ensure_progress(h, model, options, &OnPiece, user, out err);

    internal static IntPtr ChatStream(IntPtr h, string model, string request, IntPtr user, out IntPtr err) =>
        Native.cavs_mesh_chat_stream(h, model, request, &OnPiece, user, out err);

    [UnmanagedCallersOnly(CallConvs = new[] { typeof(CallConvCdecl) })]
    private static int OnPiece(byte* text, IntPtr user)
    {
        if (GCHandle.FromIntPtr(user).Target is not CallbackState state) return 1;
        if (state.Cancelled) return 0;
        if (text == null) return 1;
        try
        {
            var bytes = new ReadOnlySpan<byte>(text, (int)Strlen(text)).ToArray();
            return state.Handler(bytes) ? 1 : 0;
        }
        catch (Exception e)
        {
            state.Failure = ExceptionDispatchInfo.Capture(e);
            return 0;
        }
    }

    private static nuint Strlen(byte* p)
    {
        nuint n = 0;
        while (p[n] != 0) n++;
        return n;
    }
}
