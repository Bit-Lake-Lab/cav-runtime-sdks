// swift-tools-version:5.9
// The CAV Runtime for Swift: AI models on the user's own Mac, iPhone or iPad.
// The runtime comes as CavRuntimeFFI.xcframework, from this repository's
// runtime-<version> release, pinned by checksum.

import Foundation
import PackageDescription

let runtimeVersion = "0.11.0"
let ffiChecksum = "c00e194acc93ffcc45a8cd9d730e72a1eb966167218ab8b09b5c2fd6a8f72445"

// For work on the SDK itself: an XCFramework unpacked at swift/CavRuntimeFFI.xcframework
// is used instead of the release's.
let localFFI = "swift/CavRuntimeFFI.xcframework"
let ffi: Target = FileManager.default.fileExists(atPath: Context.packageDirectory + "/" + localFFI)
    ? .binaryTarget(name: "CavRuntimeFFI", path: localFFI)
    : .binaryTarget(
        name: "CavRuntimeFFI",
        url: "https://github.com/Bit-Lake-Lab/cav-runtime-sdks/releases/download/runtime-\(runtimeVersion)/CavRuntimeFFI-\(runtimeVersion).xcframework.zip",
        checksum: ffiChecksum)

let package = Package(
    name: "CavRuntime",
    platforms: [.macOS(.v13), .iOS(.v15)],
    products: [
        .library(name: "CavRuntime", targets: ["CavRuntime"]),
    ],
    targets: [
        ffi,
        .target(
            name: "CavRuntime",
            dependencies: ["CavRuntimeFFI"],
            path: "swift/Sources/CavRuntime",
            linkerSettings: [
                // What the runtime's static library calls (rustc --print native-static-libs).
                .linkedFramework("Foundation"),
                .linkedFramework("CoreFoundation"),
                .linkedFramework("QuartzCore"),
                .linkedFramework("Metal"),
                .linkedFramework("CoreGraphics"),
                .linkedFramework("Security", .when(platforms: [.macOS])),
                .linkedLibrary("objc"),
                .linkedLibrary("iconv"),
            ]),
        .testTarget(
            name: "CavRuntimeTests",
            dependencies: ["CavRuntime"],
            path: "swift/Tests/CavRuntimeTests"),
    ]
)
