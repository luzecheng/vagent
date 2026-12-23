#pragma once
#include <simd/simd.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace scene {
using Vec = simd_float3;
using Vec4 = simd_float4;
constexpr Vec X = {1, 0, 0}, Y = {0, 1, 0}, Z = {0, 0, 1};
constexpr float pi = 3.14159265359f;
inline Vec4 pack(Vec v, float w = 0) { return {v.x, v.y, v.z, w}; }

// Keep these structures aligned with P, I and U in film.metal.
struct Vertex {
    Vec4 position, normal;
};
struct Instance {
    Vec4 x, y, z, origin, color, material;
};
struct Uniforms {
    Vec4 eye, right, up, forward, key, env, fx, lamp;
};
static_assert(sizeof(Vertex) == 32 && sizeof(Instance) == 96 && sizeof(Uniforms) == 128);

enum Shape { Box, Sphere, Cylinder, Quad, ShapeCount };
enum Surface { Solid = 0, Round = 1, Tube = 2, Ground = 3, Glass = 4, Shadow = 5, Flare = 6 };
struct Mesh {
    std::vector<Vertex> vertices;
    std::vector<unsigned> indices;
    void add(Vec p, Vec n) { vertices.push_back({pack(p), pack(n)}); }
    void quad(unsigned a, unsigned b, unsigned c, unsigned d) {
        indices.insert(indices.end(), {a, b, c, a, c, d});
    }
};

inline std::array<Mesh, ShapeCount> meshes() {
    std::array<Mesh, ShapeCount> result;
    Mesh &box = result[Box];
    for (Vec normal : {X, Y, Z, -X, -Y, -Z}) {
        Vec x = std::abs(normal.x) > .5f ? Y : X;
        Vec y = simd_cross(normal, x);
        unsigned start = box.vertices.size();
        for (Vec corner : {-x - y, x - y, x + y, -x + y})
            box.add(normal + corner, normal);
        box.quad(start, start + 1, start + 2, start + 3);
    }
    Mesh &sphere = result[Sphere];
    constexpr int lat = 14, lon = 22;
    for (int i = 0; i <= lat; ++i) {
        for (int k = 0; k < lon; ++k) {
            float a = pi * (float(i) / lat - .5f), t = 2 * pi * k / lon;
            Vec n = Y * sinf(a) + Vec{cosf(t), 0, sinf(t)} * cosf(a);
            sphere.add(n, n);
            if (i) {
                unsigned h = (i - 1) * lon + k, q = (i - 1) * lon + (k + 1) % lon;
                sphere.quad(h, h + lon, q + lon, q);
            }
        }
    }
    Mesh &cylinder = result[Cylinder];
    constexpr int sides = 24;
    for (int i = 0; i < sides; ++i) {
        float a = 2 * pi * i / sides, b = 2 * pi * (i + 1) / sides;
        Vec p = {cosf(a), 0, sinf(a)}, q = {cosf(b), 0, sinf(b)};
        unsigned start = cylinder.vertices.size();
        for (Vec v : {p, q})
            for (float sign : {-1.f, 1.f})
                cylinder.add(v + sign * Y, v);
        cylinder.quad(start, start + 1, start + 3, start + 2);
        for (float sign : {-1.f, 1.f}) {
            for (Vec v : {Vec{}, p, q}) {
                cylinder.indices.push_back(cylinder.vertices.size());
                cylinder.add(v + sign * Y, sign * Y);
            }
        }
    }
    Mesh &quad = result[Quad];
    for (Vec corner : {-X - Y, X - Y, X + Y, -X + Y})
        quad.add(corner, Z);
    quad.quad(0, 1, 2, 3);
    return result;
}

struct Transparent {
    float depth;
    Shape shape;
    Instance instance;
};
struct Frame {
    int index, width, height, fps;
    Uniforms u{};
    std::array<std::vector<Instance>, ShapeCount> opaque;
    std::vector<Transparent> transparent;
    std::vector<Instance> shadows, flares;

    void camera(Vec eye, Vec target, float widthAtTarget, float tilt, float dof) {
        Vec f = simd_normalize(target - eye);
        Vec right = simd_normalize(simd_cross(f, std::abs(f.y) > .99999f ? -Z : Y));
        Vec up = simd_cross(right, f);
        float distance = simd_length(target - eye);
        u.eye = pack(eye, distance / widthAtTarget);
        u.forward = pack(f, distance);
        u.right = pack(right * cosf(tilt) + up * sinf(tilt), dof);
        u.up = pack(up * cosf(tilt) - right * sinf(tilt));
    }

    void add(Surface surface, Vec position, Vec rotation, Vec size, Vec rgb, float metal, float emission,
             float opacity) {
        if (opacity <= 0)
            return;
        Vec r = size * .5f;
        // Euler angles in radians. Local X, then Z, then Y.
        Vec x = X * cosf(rotation.y) - Z * sinf(rotation.y);
        Vec z = X * sinf(rotation.y) + Z * cosf(rotation.y);
        Vec ax = x * cosf(rotation.z) + Y * sinf(rotation.z);
        Vec b = Y * cosf(rotation.z) - x * sinf(rotation.z);
        Vec ay = b * cosf(rotation.x) + z * sinf(rotation.x);
        Vec az = z * cosf(rotation.x) - b * sinf(rotation.x);
        Shape shape = Box;
        if (surface == Round)
            shape = Sphere;
        if (surface == Tube) {
            shape = Cylinder;
            r.z = r.x;
        }
        if (surface == Shadow || surface == Flare) {
            shape = Quad;
            if (surface == Shadow) {
                ay = az;
                r.y = r.z;
                az = Y;
            } else {
                ax = u.right.xyz;
                ay = u.up.xyz;
                az = u.forward.xyz;
            }
            r.z = .0001f;
        }
        if (simd_reduce_min(r) < 1e-7f)
            return;
        Vec offset = position - u.eye.xyz;
        float depth = simd_dot(offset, u.forward.xyz);
        // Conservative sphere test using the same aspect as the vertex shader.
        float radius = simd_length(r), h = .5f / u.eye.w, v = h * float(height) / width;
        if (depth + radius < .025f ||
            std::abs(simd_dot(offset, u.right.xyz)) > depth * h + radius * sqrtf(1 + h * h) ||
            std::abs(simd_dot(offset, u.up.xyz)) > depth * v + radius * sqrtf(1 + v * v))
            return;

        Instance instance = {pack(ax * r.x),     pack(ay * r.y),
                             pack(az * r.z),     pack(position, float(surface)),
                             pack(rgb, opacity), Vec4{metal, emission, 0, 0}};
        if (surface == Shadow)
            shadows.push_back(instance);
        else if (surface == Flare)
            flares.push_back(instance);
        else if (surface == Glass || opacity < 1.f)
            transparent.push_back({depth, shape, instance});
        else
            opaque[shape].push_back(instance);
    }
};
} // namespace scene
