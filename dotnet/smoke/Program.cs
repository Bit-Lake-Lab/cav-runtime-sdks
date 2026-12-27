using BitLakeLab.Cav.Runtime;

if (args.Length != 2)
{
    Console.Error.WriteLine("usage: Smoke <data dir> <model>");
    return 2;
}
var (dataDir, model) = (args[0], args[1]);
Console.WriteLine($"BitLakeLab.Cav.Runtime {CavRuntime.Version}, runtime {CavRuntime.RuntimeVersion}");
using var rt = new CavRuntime(new CavRuntimeOptions { DataDirectory = dataDir });
await rt.EnsureAsync(model);
var request = CavRuntime.ChatRequest(CavRuntime.Message("user", "Say hello."));
request["max_tokens"] = 16;
var text = "";
await foreach (var piece in rt.ChatStreamAsync(model, request)) text += piece;
Console.WriteLine($"reply: {text}");
return text.Length > 0 ? 0 : 1;
