#pragma once
// Fireworks screensaver art, authored as ASCII bitmaps like fish_sprite.h so
// the silhouette is exactly what we draw.
//
// The streak pattern is the freeze-frame of a shell bursting: every '#' is one
// radial streak tip measured from the sprite centre (12, 6).  Frame 0 is the
// wide flash, frame 1 is the same burst a beat later with two more streaks.
// IdleAnim shows these for the first two ticks of a burst, then continues the
// streak lines procedurally, so the art and the motion always agree.
namespace vtg {
namespace firework {

// Radial streak pattern, 24x12.  Both frames share the burst centre.
constexpr int kStreakW = 24;
constexpr int kStreakH = 12;
constexpr int kStreakFrames = 2;
constexpr int kCentreX = kStreakW / 2;
constexpr int kCentreY = kStreakH / 2;

/// Row `y` of burst frame `f` (nullptr when out of range).
inline const char* streak_row(int f, int y) {
    static const char kFrames[kStreakFrames][kStreakH][kStreakW + 1] = {
        {   // frame 0: twelve-streak flash
            "........................",
            "..........#.............",
            "...........#............",
            "....#...............#...",
            "........................",
            ".................#......",
            ".....#..........#.......",
            "........................",
            "#...............#.......",
            "....................#...",
            "..........#.....#.......",
            "........................",
        },
        {   // frame 1: the flash rotated a beat, two streaks longer
            "........................",
            "..........#.........#...",
            "........................",
            "....#................#..",
            "........................",
            ".................#......",
            "......#.................",
            "............#.......#...",
            "#.......................",
            "....................#...",
            "........#...............",
            "...............#........",
        },
    };
    if (f < 0 || f >= kStreakFrames || y < 0 || y >= kStreakH) return nullptr;
    return kFrames[f][y];
}

/// True when the pixel at (x, y) of burst frame `f` is a streak tip.
inline bool streak_pixel(int f, int x, int y) {
    const char* r = streak_row(f, y);
    return r && x >= 0 && x < kStreakW && r[x] == '#';
}

}  // namespace firework
}  // namespace vtg
