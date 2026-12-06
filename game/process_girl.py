# -*- coding: utf-8 -*-
"""把 girl.png（带草地背景的服务员立绘）抠成透明像素贴图 girl-sprite.png。
仅用 Python 标准库：手写 PNG 解码/编码 + 洪水填充抠背景 + 最近邻缩放。"""
import zlib, struct, sys

SRC = "girl.png"
DST = "girl-sprite.png"

def read_png(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not png"
    pos = 8
    chunks = []
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos+4])[0]
        typ = data[pos+4:pos+8]
        chdata = data[pos+8:pos+8+ln]
        chunks.append((typ, chdata))
        pos += 12 + ln
    ihdr = next(d for t, d in chunks if t == b"IHDR")
    w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", ihdr)
    assert depth == 8 and inter == 0, f"unsupported png depth={depth} inter={inter}"
    bpp = {2:3, 6:4, 0:1, 4:2}[ctype]
    idat = b"".join(d for t, d in chunks if t == b"IDAT")
    raw = zlib.decompress(idat)
    stride = w * bpp
    out = bytearray(w*h*bpp)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        ft = raw[p]; p += 1
        line = bytearray(raw[p:p+stride]); p += stride
        if ft == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i-bpp]) & 255
        elif ft == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif ft == 3:
            for i in range(stride):
                line[i] = (line[i] + ((line[i-bpp] if i>=bpp else 0) + prev[i])//2) & 255
        elif ft == 4:
            for i in range(stride):
                a = line[i-bpp] if i>=bpp else 0
                b = prev[i]
                c = prev[i-bpp] if i>=bpp else 0
                pp = a + b - c
                pa, pb, pc = abs(pp-a), abs(pp-b), abs(pp-c)
                pr = a if (pa<=pb and pa<=pc) else (b if pb<=pc else c)
                line[i] = (line[i] + pr) & 255
        out[y*stride:(y+1)*stride] = line
        prev = line
    return w, h, bpp, out

def write_png(path, w, h, rgba):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y*w*4:(y+1)*w*4])
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t+d) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)

def is_grass(r, g, b):
    # 草地：绿明显大于红和蓝
    return g > r + 8 and g > b + 18 and g > 55

def process():
    w, h, bpp, px = read_png(SRC)
    print(f"source: {w}x{h} bpp={bpp}")
    # 转成 RGBA
    rgba = bytearray(w*h*4)
    for i in range(w*h):
        si = i*bpp; di = i*4
        if bpp == 4:
            rgba[di:di+4] = px[si:si+4]
        else:
            rgba[di:di+3] = px[si:si+3]
            rgba[di+3] = 255
    # 强制清掉右下角水印区域（AI生成 / WorkBuddy 字样）
    wx0, wy0 = int(w*0.86), int(h*0.90)
    for y in range(wy0, h):
        for x in range(wx0, w):
            rgba[(y*w+x)*4+3] = 0
    # 全局颜色判定：草地为绿系（g 明显大于 r 和 b），角色主体粉/蓝/白/黑不受影响
    for i in range(w*h):
        di = i*4
        r, g, b = rgba[di], rgba[di+1], rgba[di+2]
        if is_grass(r, g, b):
            rgba[di+3] = 0
    # 统计 + 求非透明边界框
    minx, miny, maxx, maxy = w, h, 0, 0
    cnt = 0
    for y in range(h):
        for x in range(w):
            if rgba[(y*w+x)*4+3] > 40:
                cnt += 1
                if x<minx: minx=x
                if x>maxx: maxx=x
                if y<miny: miny=y
                if y>maxy: maxy=y
    print(f"opaque pixels: {cnt} bbox=({minx},{miny})-({maxx},{maxy}) size={maxx-minx+1}x{maxy-miny+1}")
    if cnt == 0:
        print("ERROR: nothing left"); sys.exit(1)
    # 裁剪，留 2px 边
    pad = 2
    minx=max(0,minx-pad); miny=max(0,miny-pad)
    maxx=min(w-1,maxx+pad); maxy=min(h-1,maxy+pad)
    cw, chh = maxx-minx+1, maxy-miny+1
    crop = bytearray(cw*chh*4)
    for y in range(chh):
        for x in range(cw):
            si = ((miny+y)*w + (minx+x))*4
            crop[(y*cw+x)*4:(y*cw+x)*4+4] = rgba[si:si+4]
    # 最近邻缩放到目标高度
    target_h = 76
    scale = target_h / chh
    tw = max(1, round(cw*scale))
    th = target_h
    out = bytearray(tw*th*4)
    for y in range(th):
        sy = min(chh-1, int(y/scale))
        for x in range(tw):
            sx = min(cw-1, int(x/scale))
            out[(y*tw+x)*4:(y*tw+x)*4+4] = crop[(sy*cw+sx)*4:(sy*cw+sx)*4+4]
    write_png(DST, tw, th, out)
    print(f"written {DST}: {tw}x{th}")

if __name__ == "__main__":
    process()
