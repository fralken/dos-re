/* Reconstruction of bench/gems.exe (Open Watcom, 16-bit, small model). */
#include <i86.h>
#include <stdio.h>
#include <string.h>

#define MAP_WIDTH   20
#define MAP_HEIGHT  12
#define MAX_ENEMIES 6

#define SCREEN_WIDTH  320
#define SCREEN_HEIGHT 200
#define TILE_SIZE     16
#define MAX_BAR_WIDTH 280

enum game_state { PLAYING, WON, LOST, QUIT };

enum tile { TILE_EMPTY, TILE_WALL, TILE_GEM, TILE_TRAP, TILE_EXIT, TILE_COUNT };

/* Any other type keeps moving in its direction and bounces off walls. */
enum enemy_type { ENEMY_PATROL, ENEMY_RANDOM, ENEMY_CHASER };

struct enemy {
    unsigned char x, y;
    signed char dx, dy;
    unsigned char type;
};

const unsigned char tile_colors[TILE_COUNT] = { 0, 7, 11, 4, 10 };
unsigned char __far *screen = (unsigned char __far *)0xa0000000UL;

unsigned char map[MAP_HEIGHT][MAP_WIDTH];
unsigned char player_x, player_y;
int lives;
long score;
int gems_left;
int turn;
int enemy_count;
int state;
unsigned long seed;
unsigned checksum;
struct enemy enemies[MAX_ENEMIES];
unsigned char start_x, start_y;

/* Pseudo-random number in 0..n-1. */
unsigned rnd(unsigned n)
{
    seed = seed * 1103515245UL + 12345;
    return (unsigned)((seed >> 16) % n);
}

void set_video_mode(unsigned char mode)
{
    union REGS regs;

    regs.h.ah = 0;
    regs.h.al = mode;
    int86(0x10, &regs, &regs);
}

/* Load and validate a level file. Returns 1 on success. */
int load_level(const char *path)
{
    unsigned char header[8];
    FILE *f;
    int x, y, i;

    f = fopen(path, "rb");
    if (f == NULL)
        return 0;
    if (fread(header, 1, 8, f) != 8 || memcmp(header, "GM1", 3) != 0)
        goto fail;
    start_x = header[3];
    start_y = header[4];
    enemy_count = header[5];
    seed = header[6] | ((unsigned)header[7] << 8);
    if (header[3] >= MAP_WIDTH || header[4] >= MAP_HEIGHT || enemy_count > MAX_ENEMIES
            || fread(map, 1, sizeof(map), f) != sizeof(map))
        goto fail;
    gems_left = 0;
    for (y = 0; y < MAP_HEIGHT; y++) {
        for (x = 0; x < MAP_WIDTH; x++) {
            if (map[y][x] >= TILE_COUNT)
                goto fail;
            if (map[y][x] == TILE_GEM)
                gems_left++;
        }
    }
    for (i = 0; i < enemy_count; i++) {
        if (fread(&enemies[i], sizeof(struct enemy), 1, f) != 1
                || enemies[i].x >= MAP_WIDTH || enemies[i].y >= MAP_HEIGHT)
            goto fail;
    }
    fclose(f);
    player_x = start_x;
    player_y = start_y;
    lives = 3;
    return 1;
fail:
    fclose(f);
    return 0;
}
