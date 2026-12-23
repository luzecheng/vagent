#pragma once
#import <Foundation/Foundation.h>
#include <stdexcept>
#include <string>
#include "world.hpp"

namespace scene {
inline void require(bool ok, const char *message) {
    if (!ok)
        throw std::runtime_error(message);
}

inline double number(id value, double min = -1.e7, double max = 1.e7) {
    require([value isKindOfClass:NSNumber.class] &&
                CFGetTypeID((__bridge CFTypeRef)value) != CFBooleanGetTypeID(),
            "expected number");
    double n = [value doubleValue];
    require(std::isfinite(n) && n >= min && n <= max, "number outside allowed range");
    return n;
}

inline int integer(id value, int min, int max) {
    double n = number(value, min, max);
    require(n == std::floor(n), "expected integer");
    return static_cast<int>(n);
}

inline Vec vector3(NSArray *values) {
    require([values isKindOfClass:NSArray.class] && values.count == 3, "expected XYZ vector");
    return Vec{float(number(values[0])), float(number(values[1])), float(number(values[2]))};
}

inline Vec color(NSString *hex) {
    require([hex isKindOfClass:NSString.class] && hex.length == 7 && [hex hasPrefix:@"#"],
            "expected #RRGGBB");
    unsigned rgb = 0;
    for (int i = 1; i <= 6; ++i) {
        unichar c = [hex characterAtIndex:i];
        rgb <<= 4;
        if (c >= '0' && c <= '9')
            rgb += c - '0';
        else if (c >= 'a' && c <= 'f')
            rgb += 10 + c - 'a';
        else if (c >= 'A' && c <= 'F')
            rgb += 10 + c - 'A';
        else
            throw std::runtime_error("invalid hex color");
    }
    Vec srgb = Vec{float(rgb >> 16), float((rgb >> 8) & 255), float(rgb & 255)} / 255.f;
    return srgb * srgb;
}

inline Surface material(NSString *kind) {
    require([kind isKindOfClass:NSString.class], "expected primitive kind");
    if ([kind isEqualToString:@"box"])
        return Solid;
    if ([kind isEqualToString:@"glass"])
        return Glass;
    if ([kind isEqualToString:@"sphere"])
        return Round;
    if ([kind isEqualToString:@"cylinder"])
        return Tube;
    if ([kind isEqualToString:@"ground"])
        return Ground;
    if ([kind isEqualToString:@"shadow"])
        return Shadow;
    if ([kind isEqualToString:@"flare"])
        return Flare;
    throw std::runtime_error("unknown primitive kind");
}

// The host supplies one fully interpolated frame at a time. No project-provided
// code, scene imports, filesystem references or shader snippets are evaluated.
inline Frame parseFrame(const std::string &line) {
    NSData *data =
        [NSData dataWithBytesNoCopy:const_cast<char *>(line.data()) length:line.size() freeWhenDone:NO];
    NSDictionary *record = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
    require([record isKindOfClass:NSDictionary.class], "expected a JSON object");
    Frame frame;
    frame.index = integer(record[@"frame"], 0, 999999);
    frame.width = integer(record[@"width"], 64, 4096);
    frame.height = integer(record[@"height"], 64, 4096);
    frame.fps = integer(record[@"fps"], 1, 120);

    NSDictionary *cam = record[@"camera"], *light = record[@"light"];
    require([cam isKindOfClass:NSDictionary.class] && [light isKindOfClass:NSDictionary.class],
            "expected camera and light");
    Vec eye = vector3(cam[@"eye"]), target = vector3(cam[@"target"]);
    require(simd_length(eye - target) > 1e-6f, "camera eye equals target");
    frame.camera(eye, target, number(cam[@"width"], 1e-6), number(cam[@"tilt"]), number(cam[@"dof"], 0));
    Vec key = vector3(light[@"key"]);
    require(simd_length(key) > 1e-6f, "zero-length key light");
    frame.u.key = pack(simd_normalize(key));
    frame.u.lamp = pack(vector3(light[@"lamp"]), number(light[@"power"], 0));
    frame.u.env = {float(number(light[@"warmth"], 0, 1)), float(number(light[@"fog"], 0)),
                   float(number(light[@"sky"], 0)), float(number(light[@"exposure"], 0))};
    frame.u.fx = {float(frame.width), float(frame.height), float(frame.index) / frame.fps, frame.u.env.x};

    NSArray *objects = record[@"objects"];
    require([objects isKindOfClass:NSArray.class] && objects.count <= 4096, "invalid object list");
    for (NSDictionary *obj in objects) {
        require([obj isKindOfClass:NSDictionary.class], "expected primitive");
        Vec size = vector3(obj[@"size"]);
        require(simd_reduce_min(size) >= 0, "negative dimensions");
        frame.add(material(obj[@"kind"]), vector3(obj[@"position"]), vector3(obj[@"rotation"]), size,
                  color(obj[@"color"]), number(obj[@"metallic"], 0, 1), number(obj[@"emission"], 0),
                  number(obj[@"opacity"], 0, 1));
    }
    return frame;
}
} // namespace scene
