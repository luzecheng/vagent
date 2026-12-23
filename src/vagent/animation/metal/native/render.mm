#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>
#import <Metal/Metal.h>
#include <cstdio>
#include <fstream>
#include <memory>
#include <unordered_set>
#include "input.hpp"

using namespace scene;

static void check(NSError *error) {
    if (error)
        throw std::runtime_error(error.localizedDescription.UTF8String);
}

static void saveJPEG(id<MTLBuffer> pixels, const Frame &frame, NSURL *folder) {
    CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGDataProviderRef provider =
        CGDataProviderCreateWithData(nullptr, pixels.contents, pixels.length, nullptr);
    auto flags = static_cast<CGBitmapInfo>(kCGBitmapByteOrder32Big | kCGImageAlphaNoneSkipLast);
    CGImageRef image = CGImageCreate(frame.width, frame.height, 8, 32, frame.width * 4, space, flags,
                                     provider, nullptr, false, kCGRenderingIntentDefault);
    CGDataProviderRelease(provider);
    CGColorSpaceRelease(space);
    require(image, "cannot create RGB image");
    NSMutableData *data = [NSMutableData data];
    auto encoder =
        CGImageDestinationCreateWithData((__bridge CFMutableDataRef)data, CFSTR("public.jpeg"), 1, nullptr);
    if (!encoder) {
        CGImageRelease(image);
        throw std::runtime_error("cannot create JPEG encoder");
    }
    NSDictionary *settings = @{
        (__bridge NSString *)kCGImageDestinationLossyCompressionQuality :
            @(std::max(frame.width, frame.height) > 800 ? .96 : .91)
    };
    CGImageDestinationAddImage(encoder, image, (__bridge CFDictionaryRef)settings);
    bool ok = CGImageDestinationFinalize(encoder);
    CFRelease(encoder);
    CGImageRelease(image);
    require(ok && data.length, "JPEG encoding failed");
    NSURL *url = [folder URLByAppendingPathComponent:[NSString stringWithFormat:@"%06d.jpg", frame.index]];
    NSError *error = nil;
    if (![data writeToURL:url options:NSDataWritingAtomic error:&error]) {
        check(error);
        throw std::runtime_error("could not save JPEG");
    }
}

enum Pass { Sky, Opaque, ShadowPass, Additive, Translucent };

class Renderer {
    id<MTLDevice> device;
    id<MTLLibrary> library;
    id<MTLCommandQueue> queue;
    id<MTLTexture> target, samples, depth, mediumA, mediumB, smallA, smallB;
    id<MTLRenderPipelineState> programs[5];
    id<MTLComputePipelineState> blur, resolve;
    id<MTLDepthStencilState> readDepth, writeDepth;
    id<MTLBuffer> vertices[ShapeCount], indices[ShapeCount], pixels;
    size_t indexCount[ShapeCount];
    int sampleCount = 4;

    id<MTLTexture> texture(int w, int h, int count = 1, bool isDepth = false) {
        auto format = isDepth ? MTLPixelFormatDepth32Float : MTLPixelFormatRGBA16Float;
        auto descriptor = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
                                                                             width:w
                                                                            height:h
                                                                         mipmapped:NO];
        descriptor.usage = count > 1 ? MTLTextureUsageRenderTarget
                                     : MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead |
                                           MTLTextureUsageShaderWrite;
        descriptor.storageMode = MTLStorageModePrivate;
        if (count > 1) {
            descriptor.textureType = MTLTextureType2DMultisample;
            descriptor.sampleCount = count;
        }
        auto result = [device newTextureWithDescriptor:descriptor];
        require(result, "insufficient GPU memory for render textures");
        return result;
    }

    id<MTLRenderPipelineState> pipeline(Pass pass) {
        auto descriptor = [MTLRenderPipelineDescriptor new];
        descriptor.vertexFunction = [library newFunctionWithName:pass == Sky ? @"screen" : @"vert"];
        descriptor.fragmentFunction = [library newFunctionWithName:pass == Sky ? @"atmosphere" : @"frag"];
        descriptor.rasterSampleCount = sampleCount;
        auto color = descriptor.colorAttachments[0];
        color.pixelFormat = MTLPixelFormatRGBA16Float;
        descriptor.depthAttachmentPixelFormat = MTLPixelFormatDepth32Float;
        if (pass != Sky && pass != Opaque) {
            color.blendingEnabled = YES;
            color.sourceRGBBlendFactor = pass == ShadowPass ? MTLBlendFactorSourceAlpha : MTLBlendFactorOne;
            color.destinationRGBBlendFactor =
                pass == Additive ? MTLBlendFactorOne : MTLBlendFactorOneMinusSourceAlpha;
            color.sourceAlphaBlendFactor = MTLBlendFactorZero;
            color.destinationAlphaBlendFactor = MTLBlendFactorOne;
        }
        NSError *error = nil;
        auto state = [device newRenderPipelineStateWithDescriptor:descriptor error:&error];
        check(error);
        return state;
    }

    id<MTLComputePipelineState> compute(NSString *name) {
        NSError *error = nil;
        auto state = [device newComputePipelineStateWithFunction:[library newFunctionWithName:name]
                                                           error:&error];
        check(error);
        return state;
    }

    void smooth(id<MTLCommandBuffer> command, id<MTLTexture> from, id<MTLTexture> to, Vec4 axis) {
        auto encoder = [command computeCommandEncoder];
        [encoder setComputePipelineState:blur];
        [encoder setTexture:from atIndex:0];
        [encoder setTexture:to atIndex:1];
        [encoder setBytes:&axis length:sizeof(axis) atIndex:0];
        [encoder dispatchThreads:MTLSizeMake(to.width, to.height, 1)
            threadsPerThreadgroup:MTLSizeMake(16, 16, 1)];
        [encoder endEncoding];
    }

    void draw(id<MTLRenderCommandEncoder> encoder, Shape shape, const std::vector<Instance> &instances) {
        if (instances.empty())
            return;
        auto objects = [device newBufferWithBytes:instances.data()
                                           length:instances.size() * sizeof(Instance)
                                          options:MTLResourceStorageModeShared];
        require(objects, "cannot allocate instance buffer");
        [encoder setVertexBuffer:vertices[shape] offset:0 atIndex:0];
        [encoder setVertexBuffer:objects offset:0 atIndex:1];
        [encoder drawIndexedPrimitives:MTLPrimitiveTypeTriangle
                            indexCount:indexCount[shape]
                             indexType:MTLIndexTypeUInt32
                           indexBuffer:indices[shape]
                     indexBufferOffset:0
                         instanceCount:instances.size()];
    }

  public:
    const int width, height, fps;
    Renderer(id<MTLDevice> gpu, NSString *shader, const Frame &frame)
        : device(gpu), width(frame.width), height(frame.height), fps(frame.fps) {
        NSError *error = nil;
        NSString *source = [NSString stringWithContentsOfFile:shader
                                                     encoding:NSUTF8StringEncoding
                                                        error:&error];
        check(error);
        library = [device newLibraryWithSource:source options:nil error:&error];
        if (!library)
            check(error);
        queue = [device newCommandQueue];
        require(queue && library, "cannot initialize GPU command queue or shaders");
        if (![device supportsTextureSampleCount:sampleCount])
            sampleCount = 2;
        require([device supportsTextureSampleCount:sampleCount], "Metal device lacks multisampling");
        target = texture(width, height);
        samples = texture(width, height, sampleCount);
        depth = texture(width, height, sampleCount, true);
        mediumA = texture(width / 3, height / 3);
        mediumB = texture(width / 3, height / 3);
        smallA = texture(width / 12, height / 12);
        smallB = texture(width / 12, height / 12);
        for (Pass p : {Sky, Opaque, ShadowPass, Additive, Translucent})
            programs[p] = pipeline(p);
        auto state = [MTLDepthStencilDescriptor new];
        state.depthCompareFunction = MTLCompareFunctionLessEqual;
        state.depthWriteEnabled = YES;
        writeDepth = [device newDepthStencilStateWithDescriptor:state];
        state.depthWriteEnabled = NO;
        readDepth = [device newDepthStencilStateWithDescriptor:state];
        resolve = compute(@"resolve");
        blur = compute(@"blur");
        pixels = [device newBufferWithLength:width * height * 4 options:MTLResourceStorageModeShared];
        require(pixels && readDepth && writeDepth, "cannot initialize GPU buffers");
        const auto geometry = meshes();
        for (int i = 0; i < ShapeCount; ++i) {
            const auto &g = geometry[i];
            indexCount[i] = g.indices.size();
            vertices[i] = [device newBufferWithBytes:g.vertices.data()
                                              length:g.vertices.size() * sizeof(Vertex)
                                             options:MTLResourceStorageModeShared];
            indices[i] = [device newBufferWithBytes:g.indices.data()
                                             length:g.indices.size() * sizeof(unsigned)
                                            options:MTLResourceStorageModeShared];
            require(vertices[i] && indices[i], "cannot allocate mesh buffers");
        }
    }

    id<MTLBuffer> render(Frame &frame) {
        require(width == frame.width && height == frame.height && fps == frame.fps,
                "width, height and fps must match across frames");
        auto command = [queue commandBuffer];
        require(command, "cannot create Metal command buffer");
        auto pass = [MTLRenderPassDescriptor renderPassDescriptor];
        auto color = pass.colorAttachments[0];
        color.texture = samples;
        color.resolveTexture = target;
        color.loadAction = MTLLoadActionClear;
        color.storeAction = MTLStoreActionMultisampleResolve;
        pass.depthAttachment.texture = depth;
        pass.depthAttachment.loadAction = MTLLoadActionClear;
        pass.depthAttachment.clearDepth = 1.;
        auto encoder = [command renderCommandEncoderWithDescriptor:pass];
        require(encoder, "cannot create Metal render encoder");
        const Uniforms &u = frame.u;
        [encoder setCullMode:MTLCullModeNone];
        [encoder setDepthStencilState:readDepth];
        [encoder setFragmentBytes:&u length:sizeof(u) atIndex:0];
        [encoder setVertexBytes:&u length:sizeof(u) atIndex:2];
        [encoder setRenderPipelineState:programs[Sky]];
        [encoder drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [encoder setDepthStencilState:writeDepth];
        [encoder setRenderPipelineState:programs[Opaque]];
        for (int i = 0; i < ShapeCount; ++i)
            draw(encoder, Shape(i), frame.opaque[i]);
        [encoder setDepthStencilState:readDepth];
        [encoder setRenderPipelineState:programs[ShadowPass]];
        draw(encoder, Quad, frame.shadows);
        [encoder setRenderPipelineState:programs[Additive]];
        draw(encoder, Quad, frame.flares);
        // Keep the painter's order across different transparent mesh types.
        [encoder setRenderPipelineState:programs[Translucent]];
        auto &items = frame.transparent;
        std::stable_sort(items.begin(), items.end(),
                         [](const Transparent &a, const Transparent &b) { return a.depth > b.depth; });
        std::vector<Instance> run;
        for (size_t i = 0; i < items.size(); ++i) {
            run.push_back(items[i].instance);
            if (i + 1 == items.size() || items[i + 1].shape != items[i].shape) {
                draw(encoder, items[i].shape, run);
                run.clear();
            }
        }
        [encoder endEncoding];

        smooth(command, target, mediumA, Vec4{.8f / mediumA.width, 0, 1, 0});
        smooth(command, mediumA, mediumB, Vec4{0, .8f / mediumA.height, 0, 0});
        smooth(command, mediumB, smallA, Vec4{1.22f / smallA.width, 0, 0, 0});
        smooth(command, smallA, smallB, Vec4{0, 1.22f / smallA.height, 0, 0});
        auto output = [command computeCommandEncoder];
        [output setComputePipelineState:resolve];
        [output setTexture:target atIndex:0];
        [output setTexture:mediumB atIndex:1];
        [output setTexture:smallB atIndex:2];
        [output setBuffer:pixels offset:0 atIndex:0];
        [output setBytes:&u length:sizeof(u) atIndex:1];
        [output dispatchThreads:MTLSizeMake(width, height, 1) threadsPerThreadgroup:MTLSizeMake(16, 16, 1)];
        [output endEncoding];
        [command commit];
        [command waitUntilCompleted];
        check(command.error);
        require(command.status == MTLCommandBufferStatusCompleted, "GPU did not complete frame");
        return pixels;
    }
};

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 4) {
            fprintf(stderr, "usage: render /path/film.metal frames.ndjson output-directory\n");
            return 2;
        }
        size_t lineNumber = 0;
        try {
            NSString *shader = [NSString stringWithUTF8String:argv[1]];
            NSURL *folder = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[3]] isDirectory:YES];
            std::ifstream stream(argv[2]);
            require(stream.is_open(), "cannot read NDJSON");
            std::unique_ptr<Renderer> renderer;
            std::unordered_set<int> seen;
            std::string line;
            while (std::getline(stream, line)) {
                @autoreleasepool {
                    ++lineNumber;
                    auto frame = parseFrame(line);
                    require(seen.insert(frame.index).second, "duplicate frame index");
                    if (!renderer) {
                        auto gpu = MTLCreateSystemDefaultDevice();
                        if (!gpu) {
                            fprintf(stderr, "Metal unavailable\n");
                            return 3;
                        }
                        renderer = std::make_unique<Renderer>(gpu, shader, frame);
                        NSError *error = nil;
                        [[NSFileManager defaultManager] createDirectoryAtURL:folder
                                                 withIntermediateDirectories:YES
                                                                  attributes:nil
                                                                       error:&error];
                        check(error);
                    }
                    saveJPEG(renderer->render(frame), frame, folder);
                    printf("%d\n", frame.index);
                    fflush(stdout);
                }
            }
            require(stream.eof() && lineNumber > 0, "empty or unreadable NDJSON");
            return 0;
        } catch (const std::exception &error) {
            fprintf(stderr, "Metal renderer at record %zu: %s\n", lineNumber, error.what());
            return 1;
        }
    }
}
