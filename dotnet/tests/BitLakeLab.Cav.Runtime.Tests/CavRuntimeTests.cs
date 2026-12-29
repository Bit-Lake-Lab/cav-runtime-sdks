using System.Text.Json.Nodes;
using BitLakeLab.Cav.Runtime;
using Xunit;

namespace BitLakeLab.Cav.Runtime.Tests;

/// <summary>Tests that need only the library run everywhere (CAV_RUNTIME_LIBRARY names it, or it
/// is beside the test). Those that run a model need CAV_RUNTIME_TEST_MODEL (a catalog id, for
/// instance smollm-135m); CAV_RUNTIME_TEST_DATA shares a data folder between runs.</summary>
public class CavRuntimeTests
{
    private static readonly string? Model = Environment.GetEnvironmentVariable("CAV_RUNTIME_TEST_MODEL");
    private static readonly string Data = Environment.GetEnvironmentVariable("CAV_RUNTIME_TEST_DATA") is { Length: > 0 } d
        ? d
        : Path.Combine(Path.GetTempPath(), $"cav-runtime-dotnet-{Environment.ProcessId}");

    private static string Dir(string sub) => Path.Combine(Data, sub);

    private static string Text(JsonObject reply) => reply["choices"]![0]!["message"]!["content"]!.GetValue<string>();
    private static string? Finish(JsonObject reply) => reply["choices"]![0]!["finish_reason"]?.GetValue<string>();

    [Fact]
    public void Versions()
    {
        Assert.Equal("0.4.0", CavRuntime.Version);
        Assert.StartsWith("0.11.", CavRuntime.RuntimeVersion);
    }

    [Fact]
    public void ErrorsFromJson()
    {
        var e = new CavRuntimeException("MESH-E-CANCELLED", "stopped");
        Assert.True(e.IsCancelled);
        Assert.Equal("MESH-E-CANCELLED: stopped", e.ToString());
        Assert.False(new CavRuntimeException("MESH-E-NO-SPACE", "full").IsCancelled);
    }

    [Fact]
    public void ChatRequestHasTheMessages()
    {
        var req = CavRuntime.ChatRequest(CavRuntime.Message("user", "hi"));
        req["max_tokens"] = 8;
        Assert.Equal("""{"messages":[{"role":"user","content":"hi"}],"max_tokens":8}""", req.ToJsonString());
    }

    [Fact]
    public async Task OpenCallsAndDispose()
    {
        var rt = new CavRuntime(new CavRuntimeOptions { DataDirectory = Dir("open") });
        var info = await rt.DeviceInfoAsync();
        Assert.NotEmpty(info);
        await rt.InstalledAsync();
        rt.Dispose();
        rt.Dispose();
        Assert.True(rt.IsDisposed);
        var e = await Assert.ThrowsAsync<CavRuntimeException>(() => rt.InstalledAsync());
        Assert.Equal("MESH-E-INVALID", e.Code);
    }

    [Fact]
    public void BadConfigThrows()
    {
        Assert.Throws<CavRuntimeException>(() => new CavRuntime(new CavRuntimeOptions
        {
            DataDirectory = Dir("bad"),
            Config = new Dictionary<string, JsonNode?> { ["requires"] = "not a list" },
        }));
    }

    [Fact]
    public async Task UnknownModelThrows()
    {
        using var rt = new CavRuntime(new CavRuntimeOptions { DataDirectory = Dir("unknown") });
        await Assert.ThrowsAsync<CavRuntimeException>(() => rt.EnsureAsync("no-such-model-anywhere"));
    }

    private static async Task<(CavRuntime, string)> OpenWithModel()
    {
        Assert.SkipWhen(Model is null, "set CAV_RUNTIME_TEST_MODEL");
        var rt = new CavRuntime(new CavRuntimeOptions { DataDirectory = Dir("models") });
        var phases = new List<string>();
        await rt.EnsureAsync(Model!, new EnsureOptions
        {
            OnProgress = ev =>
            {
                if (ev["phase"]?.GetValue<string>() is { } p) lock (phases) phases.Add(p);
                return true;
            },
        });
        Assert.Equal("load", phases[^1]);
        return (rt, Model!);
    }

    [Fact]
    public async Task Chat()
    {
        var (rt, model) = await OpenWithModel();
        using (rt)
        {
            var req = CavRuntime.ChatRequest(CavRuntime.Message("user", "Say hello."));
            req["max_tokens"] = 12;
            Assert.NotEmpty(Text(await rt.ChatAsync(model, req)));
        }
    }

    [Fact]
    public async Task Decide()
    {
        var (rt, model) = await OpenWithModel();
        using (rt)
        {
            var r = await rt.DecideAsync(model, new JsonObject
            {
                ["state"] = "I was charged twice.",
                ["questions"] = new JsonObject
                {
                    ["team"] = new JsonObject { ["type"] = "choice", ["criteria"] = new JsonArray("billing", "shipping") },
                },
            });
            Assert.Contains(r["answers"]!["team"]!["choice"]!.GetValue<string>(), new[] { "billing", "shipping" });
        }
    }

    [Fact]
    public async Task StreamStopAndCancel()
    {
        var (rt, model) = await OpenWithModel();
        using (rt)
        {
            var req = CavRuntime.ChatRequest(CavRuntime.Message("user", "Tell me a long story."));
            req["max_tokens"] = 64;
            var pieces = new List<string>();
            var reply = await rt.ChatAsync(model, req, p => { pieces.Add(p); return pieces.Count < 3; });
            Assert.Equal("cancelled", Finish(reply));
            Assert.Equal(3, pieces.Count);

            var streamed = new List<string>();
            await foreach (var piece in rt.ChatStreamAsync(model, req))
            {
                streamed.Add(piece);
                if (streamed.Count == 2) break;
            }
            Assert.Equal(2, streamed.Count);

            using var cts = new CancellationTokenSource();
            var n = 0;
            reply = await rt.ChatAsync(model, req, _ => { if (++n == 2) cts.Cancel(); return true; }, cts.Token);
            Assert.Equal("cancelled", Finish(reply));
        }
    }

    [Fact]
    public async Task EnsureStopsWhenAsked()
    {
        Assert.SkipWhen(Model is null, "set CAV_RUNTIME_TEST_MODEL");
        using var rt = new CavRuntime(new CavRuntimeOptions { DataDirectory = Dir("models") });
        var e = await Assert.ThrowsAsync<CavRuntimeException>(() =>
            rt.EnsureAsync(Model!, new EnsureOptions { OnProgress = _ => false }));
        Assert.True(e.IsCancelled, e.ToString());
    }
}
