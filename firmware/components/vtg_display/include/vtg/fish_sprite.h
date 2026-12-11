#pragma once
// Clownfish screensaver sprite, authored as a bitmap so the silhouette is
// exactly what we draw.  26x14 pixels, two frames: the body, bands, eye and
// fins are identical, only the tail fin beats between them.
//
// '#' = lit pixel, '.' = background.  The fish faces right; IdleAnim mirrors
// the columns when it swims left.
namespace vtg {
namespace fish {

constexpr int kSpriteW = 26;
constexpr int kSpriteH = 14;
constexpr int kFrameCount = 2;

/// Row `y` of frame `f` (nullptr when out of range).
inline const char* row(int f, int y) {
    static const char kFrames[kFrameCount][kSpriteH][kSpriteW + 1] = {
        {   // frame 0: tail fin fully spread
            "..............####........",
            "............########......",
            "...........########.......",
            "..##.....##........##.....",
            ".#..#...###...##...####...",
            "#....###.##...##...##..###",
            "#........##...##...##.##.#",
            "#........##...##...##.##.#",
            "#....#.#.##...##...##..###",
            ".#..#...###...##...####...",
            "..##.....##...##...##.....",
            "..##.......########.......",
            "............########......",
            "..............####........",
        },
        {   // frame 1: tail fin closed
            "..............####........",
            "............########......",
            "...........########.......",
            ".........##........##.....",
            "..##....###...##...####...",
            ".#..####.##...##...##..###",
            "#....#...##...##...##.##.#",
            "#........##...##...##.##.#",
            "#....###.##...##...##..###",
            ".#..#...###...##...####...",
            "..##.....##...##...##.....",
            "...........########.......",
            "............########......",
            "..............####........",
        },
    };
    if (f < 0 || f >= kFrameCount || y < 0 || y >= kSpriteH) return nullptr;
    return kFrames[f][y];
}

/// True when the pixel at (x, y) of frame `f` is lit.
inline bool pixel(int f, int x, int y) {
    const char* r = row(f, y);
    return r && x >= 0 && x < kSpriteW && r[x] == '#';
}

}  // namespace fish
}  // namespace vtg
