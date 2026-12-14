// Generate a single-size iOS 16+ app icon locally. Never upload a private screenshot to an icon service.
import Foundation
import CoreGraphics
import ImageIO

let dir = URL(fileURLWithPath: "App/Brand.xcassets", isDirectory: true)
let icons = dir.appendingPathComponent("AppIcon.appiconset", isDirectory: true)
try FileManager.default.createDirectory(at: icons, withIntermediateDirectories: true)
let ctx = CGContext(data: nil, width: 1024, height: 1024, bitsPerComponent: 8, bytesPerRow: 4096,
    space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
ctx.setFillColor(red: 35/255, green: 84/255, blue: 218/255, alpha: 1)
ctx.fill(CGRect(x: 0, y: 0, width: 1024, height: 1024))
ctx.move(to: CGPoint(x: 213, y: 405))
for (x,y) in [(619,811), (555,576), (811,576), (405,192), (469,405)] {
    ctx.addLine(to: CGPoint(x: CGFloat(x), y: CGFloat(y)))
}
ctx.closePath()
ctx.setFillColor(red: 1, green: 1, blue: 1, alpha: 1)
ctx.fillPath()
let iconURL = icons.appendingPathComponent("Icon.png") as CFURL
let dest = CGImageDestinationCreateWithURL(iconURL, "public.png" as CFString, 1, nil)!
CGImageDestinationAddImage(dest, ctx.makeImage()!, nil)
precondition(CGImageDestinationFinalize(dest), "Icon file write failed")
let info = ["version": 1, "author": "xcode"] as [String:Any]
let assets: [String:Any] = ["images": [["filename": "Icon.png", "platform":"ios", "size":"1024x1024","idiom":"universal"]], "info":info]
try JSONSerialization.data(withJSONObject: assets).write(to: icons.appendingPathComponent("Contents.json"))
try JSONSerialization.data(withJSONObject: ["info":info]).write(to: dir.appendingPathComponent("Contents.json"))
