#include <metal_stdlib>
using namespace metal;
struct U {
    float4 eye, rt, up, fw, key, env, fx, lamp;
};
struct P {
    float4 p, n;
};
struct I {
    float4 a, b, c, o, col, m;
};
struct V {
    float4 pos [[position]];
    float3 w, n, local;
    float4 col, m;
    float tag [[flat]];
};
float sat(float x) { return clamp(x, 0.f, 1.f); }
float3 sky(float3 d, constant U &u) {
    float h = d.y;
    float3 cool = mix(float3(.008, .023, .055), float3(.18, .41, .53), exp(-abs(h + .04) * 3.7));
    float3 hot = mix(float3(.011, .023, .073), float3(.95, .37, .115), exp(-abs(h + .04) * 4.1));
    float sun = pow(sat(dot(d, normalize(float3(-.28, .28, -1.)))), 7.);
    return (mix(cool, hot, u.env.x * .74) + float3(.35, .5, .61) * sun) * u.env.z;
}
vertex V vert(const device P *ps [[buffer(0)]], const device I *is [[buffer(1)]],
              constant U &u [[buffer(2)]], uint j [[vertex_id]], uint k [[instance_id]]) {
    P p = ps[j];
    I i = is[k];
    V o;
    float3 a = i.a.xyz, b = i.b.xyz, c = i.c.xyz, s = p.p.xyz, n = p.n.xyz;
    float3 w = i.o.xyz + s.x * a + s.y * b + s.z * c, d = w - u.eye.xyz;
    float t = dot(d, u.fw.xyz);
    o.w = w;
    o.n = normalize(a * (n.x / max(dot(a, a), 1e-12f)) + b * (n.y / max(dot(b, b), 1e-12f)) +
                    c * (n.z / max(dot(c, c), 1e-12f)));
    // Camera width is defined in world space at the focus plane.
    float aspect = u.fx.x / u.fx.y;
    o.pos = float4(dot(d, u.rt.xyz) * 2. * u.eye.w, dot(d, u.up.xyz) * 2. * aspect * u.eye.w, t - .025, t);
    o.local = p.p.xyz;
    o.col = i.col;
    o.m = i.m;
    o.tag = i.o.w;
    return o;
}
vertex float4 screen(uint j [[vertex_id]]) {
    return float4(j == 1 ? 3. : -1., j == 2 ? 3. : -1., .999999, 1.);
}
fragment half4 atmosphere(float4 p [[position]], constant U &u [[buffer(0)]]) {
    float2 uv = p.xy / u.fx.xy - .5;
    float3 ray =
        normalize(u.fw.xyz + u.rt.xyz * uv.x / u.eye.w - u.up.xyz * uv.y * (u.fx.y / u.fx.x) / u.eye.w);
    return half4(half3(sky(ray, u)), half(1.));
}
float noise(float2 p) { return fract(52.982 * fract(dot(p, float2(.06711056, .00583715)))); }
fragment half4 frag(V v [[stage_in]], constant U &u [[buffer(0)]]) {
    float3 view = u.eye.xyz - v.w;
    float dist = length(view), depth = -dot(view, u.fw.xyz);
    view /= max(dist, 1e-8);
    float3 n = normalize(v.n), L = u.key.xyz;
    float3 c = v.col.rgb;
    float opacity = v.col.a;
    float3 horizon = sky(-view, u);
    float fog = 1. - exp(-max(0., dist - u.fw.w * .43) * u.env.y);
    float coc = sat(abs(1. - u.fw.w / max(.02, depth)) * u.rt.w);
    if (v.tag > 4.5) {
        float r = dot(v.local.xy, v.local.xy);
        if (v.tag > 5.5)
            return half4(half3(c * (pow(sat(1. - r), 3.) * .33 + exp(-r * 19.) * .67) * v.m.y * opacity *
                               (1. - fog)),
                         0.);
        return half4(half3(mix(c, horizon, fog)), half(opacity * pow(sat(1. - r), 2.)));
    }
    float3 q = saturate(abs(v.local)), z = 1. - q;
    float e = min(max(z.x, z.y), min(max(z.x, z.z), max(z.z, z.y)));
    float fresnel = pow(sat(1. - abs(dot(view, n))), 3.);
    float3 refl = reflect(-view, n);
    float3 warmth = mix(float3(.83, 1., 1.26), float3(1.38, .81, .46), u.env.x);
    float3 lp = u.lamp.xyz - v.w;
    float rr = dot(lp, lp);
    float3 energy = mix(float3(.2, .78, 1.), float3(1., .5, .095), u.fx.w);
    float atten = u.lamp.w / (rr + .07);
    float3 rgb;
    if (v.tag == 4.) {
        float aa = max(.002, fwidth(e) * .62);
        float edge = 1. - smoothstep(.009, .017 + aa, e);
        float rail = 1. - smoothstep(.002, .006 + aa, abs(e - .06));
        float ripple = .5 + .5 * sin(11. * refl.x + 7. * refl.y + 3. * v.local.y + v.local.x);
        float sh = pow(sat(dot(refl, L)), 35.);
        float3 hilite = mix(c, float3(1., .98, .9), .38);
        float power = .65 + v.m.y;
        float3 facet = (.032 + .14 * ripple + .65 * fresnel) * c * power +
                       (.16 + .56 * fresnel) * sky(refl, u) + .08 * warmth * max(0., n.y);
        rgb =
            facet + v.m.y * c * (.04 + .23 * exp(-e * 12.)) +
            hilite * (edge * (.5 + 1.55 * v.m.y) + .42 * rail * power + sh * 2.0 + .18 * pow(ripple, 14.));
        opacity *= sat(.21 + edge * .61 + rail * .22 + fresnel * .46 + .15 * ripple + .07 * v.m.y);
        rgb *= opacity * (1. - fog);
        return half4(half3(rgb), half(opacity * (1. - fog)));
    }
    float metal = v.m.x;
    float diffuse = max(0., dot(n, L)), spec = pow(sat(dot(refl, L)), mix(9., 100., metal));
    float hemi = .5 + .5 * n.y;
    float3 fill = float3(.1, .175, .28) * (.24 + .95 * hemi) * (.32 + .68 * u.env.z);
    float rimLight = pow(sat(dot(refl, normalize(float3(.67, .22, -.5)))), 12.);
    float3 reflected = sky(refl, u);
    float3 illum = warmth * (diffuse * .91 + .16) + fill +
                   energy * atten * (.16 + .84 * sat(dot(n, lp * rsqrt(max(rr, 1e-8f)))));
    float3 metalcol = mix(float3(.9, 1., 1.1), c + .045, .77 * metal);
    rgb = c * illum +
          metalcol * ((.025 + .38 * metal) * reflected + (.08 + metal * 1.2) * spec * warmth +
                      .75 * rimLight * metal) +
          float3(.35, .64, .86) * fresnel * (.16 + .55 * metal) * (.25 + u.env.z) + c * v.m.y;
    if (v.tag == 0.)
        rgb += metalcol * (.08 + .55 * metal) * (.24 + .76 * hemi) *
               (1. - smoothstep(.003, .016 + fwidth(e) * .6, e));
    if (v.tag == 3.) {
        float2 grid = v.w.xz;
        float2 f = abs(fract(grid * .5) - .5) * 2.;
        float2 stripe = 1. - smoothstep(float2(.001), float2(.003) + fwidth(grid), f);
        float puddle = .5 + .5 * sin(grid.x * 7. + .44 * sin(grid.y * 19.) + .2 * sin(grid.y * 51.));
        rgb = c * (.55 + hemi * .22 + diffuse * .08) + .11 * reflected * (.55 + .45 * puddle) +
              (.07 * warmth) * max(stripe.x, stripe.y);
        rgb += energy * atten * (.26 + .21 * puddle);
        rgb += .002 * sin(grid.y * 85. + sin(grid.x * 9.)) + c * v.m.y;
    }
    // Glass and transparent primitives use premultiplied color.
    // Opaque alpha stores the circle of confusion for the resolve pass.
    rgb = mix(rgb, horizon, fog);
    if (opacity < 1.)
        return half4(half3(rgb * opacity), half(opacity));
    return half4(half3(rgb), half(coc));
}
constexpr sampler s(coord::normalized, address::clamp_to_edge, filter::linear);
kernel void blur(texture2d<half, access::sample> src [[texture(0)]],
                 texture2d<half, access::write> dst [[texture(1)]], constant float4 &par [[buffer(0)]],
                 uint2 id [[thread_position_in_grid]]) {
    float2 uv = (float2(id) + .5) / float2(dst.get_width(), dst.get_height());
    half4 c = 0.;
    float sum = 0.;
    for (int j = -4; j <= 4; j++) {
        half4 q = min(half4(4.), src.sample(s, uv + float(j) * par.xy));
        float f = exp(-.15 * j * j);
        if (par.z > 0.)
            q.rgb *= half(smoothstep(.33, 1.5, float(max(q.r, max(q.g, q.b)))));
        c += half(f) * q;
        sum += f;
    }
    dst.write(c / half(sum), id);
}
kernel void resolve(texture2d<half, access::sample> src [[texture(0)]],
                    texture2d<half, access::sample> sm [[texture(1)]],
                    texture2d<half, access::sample> big [[texture(2)]], device uint *dst [[buffer(0)]],
                    constant U &u [[buffer(1)]], uint2 id [[thread_position_in_grid]]) {
    float2 uv = (float2(id) + .5) / u.fx.xy;
    float4 v = float4(src.read(id));
    float3 c = v.xyz;
    if (v.a > .075) {
        float2 w = float2(1., u.fx.x / u.fx.y) * v.a * .007;
        float3 blur = c;
        for (int i = 0; i < 10; i++) {
            float a = 2.4 * i;
            blur += float3(src.sample(s, uv + w * sqrt((i + .6) * .1) * float2(cos(a), sin(a))).rgb);
        }
        c = mix(c, blur / 11., sat(v.a * 2.8));
    }
    float3 aura = float3(sm.sample(s, uv).xyz) * .205 + float3(big.sample(s, uv).xyz) * .34;
    float2 p = uv - .5;
    c = (c + aura) * u.env.w * (1. - .98 * dot(p, p));
    c = clamp(c - .003, float3(0), float3(18.));
    float3 tonemap = (c * (2.51 * c + .03)) / (c * (2.43 * c + .59) + .14);
    c = pow(clamp(tonemap, 0., 1.), float3(.47));
    c += (noise(float2(id) + fract(u.fx.z * 2.31) * 471.) - .5) * .018;
    c = saturate(c);
    uint3 b = uint3(c * 255. + .5);
    dst[id.y * uint(u.fx.x) + id.x] = b.r + (b.g << 8) + (b.b << 16) + 0xff000000;
}
