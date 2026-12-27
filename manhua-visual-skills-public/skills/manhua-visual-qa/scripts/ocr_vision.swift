import Foundation
import Vision
import AppKit

// 用法: swift ocr_vision.swift <图片路径>
// 输出: JSON 数组，元素为 {text, confidence, x, y, w, h}，坐标已归一化到 0~1

guard CommandLine.arguments.count >= 2 else {
    print("[]")
    exit(0)
}
let path = CommandLine.arguments[1]
guard let img = NSImage(contentsOfFile: path),
      let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    print("[]")
    exit(0)
}
let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.recognitionLanguages = ["zh-Hans", "en-US"]
req.usesLanguageCorrection = false
req.minimumTextHeight = 0.015
let handler = VNImageRequestHandler(cgImage: cg, options: [:])
do {
    try handler.perform([req])
    var items: [[String: Any]] = []
    for obs in req.results ?? [] {
        guard let cand = obs.topCandidates(1).first else { continue }
        let b = obs.boundingBox
        items.append([
            "text": cand.string,
            "confidence": Double(cand.confidence),
            "x": Double(b.minX),
            "y": Double(b.minY),
            "w": Double(b.width),
            "h": Double(b.height)
        ])
    }
    let data = try JSONSerialization.data(withJSONObject: items, options: [])
    print(String(data: data, encoding: .utf8) ?? "[]")
} catch {
    print("[]")
}
