using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;

namespace BitLakeLab.Cav.Runtime;

/// <summary>The runtime's C functions (cavs_mesh.h). Every char * it returns is freed with
/// <c>cavs_mesh_free_string</c>.</summary>
internal static unsafe partial class Native
{
    internal const string Library = "mesh_ffi";

    /// <summary>The environment variable that names the runtime library to load.</summary>
    internal const string LibraryEnv = "CAV_RUNTIME_LIBRARY";

    static Native()
    {
        NativeLibrary.SetDllImportResolver(typeof(Native).Assembly, Resolve);
    }

    /// <summary>Runs the static constructor, so the resolver is in place before the first call.</summary>
    internal static void EnsureResolver() => RuntimeHelpers.RunClassConstructor(typeof(Native).TypeHandle);

    /// <summary>CAV_RUNTIME_LIBRARY, else runtimes/&lt;rid&gt;/native beside the app (a project
    /// reference, a single-file app), else the host's own probing (a package reference).</summary>
    private static IntPtr Resolve(string name, Assembly assembly, DllImportSearchPath? path)
    {
        if (name != Library) return IntPtr.Zero;
        var overridePath = Environment.GetEnvironmentVariable(LibraryEnv);
        if (!string.IsNullOrEmpty(overridePath)) return NativeLibrary.Load(overridePath);
        var file = OperatingSystem.IsWindows() ? "mesh_ffi.dll" : OperatingSystem.IsMacOS() ? "libmesh_ffi.dylib" : "libmesh_ffi.so";
        var rid = (OperatingSystem.IsWindows() ? "win" : OperatingSystem.IsMacOS() ? "osx" : "linux") + "-" +
                  RuntimeInformation.ProcessArchitecture.ToString().ToLowerInvariant();
        foreach (var dir in new[] { Path.Combine(AppContext.BaseDirectory, "runtimes", rid, "native"), AppContext.BaseDirectory })
        {
            var candidate = Path.Combine(dir, file);
            if (File.Exists(candidate) && NativeLibrary.TryLoad(candidate, out var handle)) return handle;
        }
        return NativeLibrary.TryLoad(name, assembly, path, out var h) ? h : IntPtr.Zero;
    }

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_open(string config, out IntPtr err);

    [LibraryImport(Library)]
    internal static partial void cavs_mesh_close(IntPtr mesh);

    [LibraryImport(Library)]
    internal static partial IntPtr cavs_mesh_version();

    [LibraryImport(Library)]
    internal static partial void cavs_mesh_free_string(IntPtr s);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_ensure_progress(IntPtr mesh, string model, string options,
        delegate* unmanaged[Cdecl]<byte*, IntPtr, int> onEvent, IntPtr user, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_chat(IntPtr mesh, string model, string request, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_chat_stream(IntPtr mesh, string model, string request,
        delegate* unmanaged[Cdecl]<byte*, IntPtr, int> onText, IntPtr user, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_chat_or_escalate(IntPtr mesh, string local, string remote, string request,
        float threshold, out IntPtr err);

    [LibraryImport(Library)]
    internal static partial IntPtr cavs_mesh_catalog(IntPtr mesh, out IntPtr err);

    [LibraryImport(Library)]
    internal static partial IntPtr cavs_mesh_sources_catalog(IntPtr mesh, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_license(IntPtr mesh, string id, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_read_file(IntPtr mesh, string key, out IntPtr err);

    [LibraryImport(Library)]
    internal static partial IntPtr cavs_mesh_installed(IntPtr mesh, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_remove(IntPtr mesh, string model, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_unload(IntPtr mesh, string model, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_embed(IntPtr mesh, string model, string request, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_decide(IntPtr mesh, string model, string request, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_session_reset(IntPtr mesh, string session, out IntPtr err);

    [LibraryImport(Library)]
    internal static partial IntPtr cavs_mesh_device_info(IntPtr mesh, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_transcribe(IntPtr mesh, string model, string request, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_speak(IntPtr mesh, string model, string request, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_segment(IntPtr mesh, string model, string request, out IntPtr err);

    [LibraryImport(Library, StringMarshalling = StringMarshalling.Utf8)]
    internal static partial IntPtr cavs_mesh_infer(IntPtr mesh, string model, string inputs, out IntPtr err);

    /// <summary>Copies a string the runtime returned and frees it.</summary>
    internal static string? Take(IntPtr p)
    {
        if (p == IntPtr.Zero) return null;
        try { return Marshal.PtrToStringUTF8(p); }
        finally { cavs_mesh_free_string(p); }
    }
}
