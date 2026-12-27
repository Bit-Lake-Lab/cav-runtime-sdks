using System.Text.Json;
using System.Text.Json.Nodes;

namespace BitLakeLab.Cav.Runtime;

/// <summary>A call the runtime refused or that failed.</summary>
public class CavRuntimeException : Exception
{
    /// <summary>The runtime's error code, for instance <c>MESH-E-NO-SPACE</c>,
    /// <c>MESH-E-SOURCE-UNREACHABLE</c> or <c>MESH-E-CANCELLED</c>.</summary>
    public string Code { get; }

    /// <summary>The error's type as the runtime gave it (often the same as <see cref="Code"/>).</summary>
    public string Type { get; }

    /// <summary>True when the call stopped because it was cancelled or a callback asked it to.</summary>
    public bool IsCancelled => Code == "MESH-E-CANCELLED";

    /// <summary>Creates the exception.</summary>
    public CavRuntimeException(string code, string message, string? type = null) : base(message)
    {
        Code = code;
        Type = type ?? code;
    }

    /// <inheritdoc/>
    public override string ToString() => $"{Code}: {Message}";

    /// <summary>The exception for what the runtime returned in <c>err</c>.</summary>
    internal static CavRuntimeException FromJson(string? text)
    {
        if (string.IsNullOrEmpty(text))
            return new CavRuntimeException("MESH-E-UNKNOWN", "the runtime failed without saying why");
        try
        {
            if (JsonNode.Parse(text) is JsonObject body)
            {
                var err = body["error"] as JsonObject ?? body;
                var type = err["type"]?.GetValue<string>();
                var code = err["code"]?.GetValue<string>() ?? type ?? "MESH-E-UNKNOWN";
                return new CavRuntimeException(code, err["message"]?.GetValue<string>() ?? text, type);
            }
        }
        catch (Exception e) when (e is JsonException or InvalidOperationException) { }
        return new CavRuntimeException("MESH-E-UNKNOWN", text);
    }
}
