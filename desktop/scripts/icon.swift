// The kit's dial logo on a macOS-style rounded tile.
import AppKit
let a = CommandLine.arguments, src = NSImage(contentsOfFile: a[1])!, S = 1024.0
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1024, pixelsHigh: 1024, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep); NSGraphicsContext.current!.imageInterpolation = .high
let tile = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 186, yRadius: 186)
NSGradient(starting: NSColor(red: 1, green: 0.98, blue: 0.94, alpha: 1), ending: NSColor(red: 0.96, green: 0.86, blue: 0.7, alpha: 1))!.draw(in: tile, angle: -90)
src.draw(in: NSRect(x: 162, y: 162, width: 700, height: 700), from: .zero, operation: .sourceOver, fraction: 1)
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: a[2]))
