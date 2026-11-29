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

/* Walls and everything outside the map are solid. */
int is_blocked(int x, int y)
{
    if (x < 0 || y < 0 || x >= MAP_WIDTH || y >= MAP_HEIGHT)
        return 1;
    if (map[y][x] == TILE_WALL)
        return 1;
    return 0;
}

void lose_life(void)
{
    player_x = start_x;
    player_y = start_y;
    lives--;
    score -= 250;
    if (lives <= 0)
        state = LOST;
}

/* Apply one command character to the player. */
void move_player(int command)
{
    int x, y;

    x = player_x;
    y = player_y;
    switch (command) {
    case 'U':
        y--;
        break;
    case 'D':
        y++;
        break;
    case 'L':
        x--;
        break;
    case 'R':
        x++;
        break;
    case 'Q':
        state = QUIT;
        return;
    default:
        score--;
        return;
    }
    if (is_blocked(x, y))
        return;
    player_x = x;
    player_y = y;
    switch (map[y][x]) {
    case TILE_GEM:
        map[y][x] = TILE_EMPTY;
        gems_left--;
        score += 100 + turn / 4 * 3;
        break;
    case TILE_TRAP:
        lose_life();
        break;
    case TILE_EXIT:
        if (gems_left == 0) {
            score += lives * 1000L;
            state = WON;
        }
        break;
    }
}

void move_enemy(struct enemy *e)
{
    int x, y;

    if (e->type == ENEMY_RANDOM) {
        /* One turn in four: pick a new direction. */
        if (rnd(4) == 0) {
            e->dx = rnd(3) - 1;
            e->dy = e->dx != 0 ? 0 : rnd(2) ? 1 : -1;
        }
    } else if (e->type == ENEMY_CHASER && (turn & 1)) {
        /* Chasers move on odd turns, horizontally first. */
        e->dx = e->dy = 0;
        if (player_x != e->x)
            e->dx = player_x > e->x ? 1 : -1;
        else if (player_y != e->y)
            e->dy = player_y > e->y ? 1 : -1;
    } else if (e->type == ENEMY_CHASER) {
        return;
    }
    x = e->x + e->dx;
    y = e->y + e->dy;
    if (is_blocked(x, y)) {
        e->dx = -e->dx;
        e->dy = -e->dy;
    } else {
        e->x = x;
        e->y = y;
    }
}

/* At most one life is lost, even with several enemies on the player. */
void check_collision(void)
{
    int i;

    for (i = 0; i < enemy_count; i++) {
        if (enemies[i].x == player_x && enemies[i].y == player_y) {
            lose_life();
            return;
        }
    }
}

void fill_rect(int x, int y, int width, int height, unsigned char color)
{
    int row;

    for (row = 0; row < height; row++)
        _fmemset(screen + (y + row) * (unsigned)SCREEN_WIDTH + x, color, width);
}

void draw_screen(void)
{
    /* x is reused as enemy index, life index and bar width: separate variables
     * change the register allocation of the original. */
    int x, y;
    unsigned char tile;

    for (y = 0; y < MAP_HEIGHT; y++) {
        for (x = 0; x < MAP_WIDTH; x++) {
            tile = map[y][x];
            fill_rect(x * TILE_SIZE, y * TILE_SIZE, TILE_SIZE, TILE_SIZE, 0);
            if (tile == TILE_WALL)
                fill_rect(x * TILE_SIZE + 1, y * TILE_SIZE + 1, 14, 14, tile_colors[tile]);
            else if (tile != TILE_EMPTY)
                fill_rect(x * TILE_SIZE + 4, y * TILE_SIZE + 4, 8, 8, tile_colors[tile]);
        }
    }
    for (x = 0; x < enemy_count; x++)
        fill_rect(enemies[x].x * TILE_SIZE + 3, enemies[x].y * TILE_SIZE + 3, 10, 10,
                  enemies[x].type + 12);
    fill_rect(player_x * TILE_SIZE + 2, player_y * TILE_SIZE + 2, 12, 12, 14);
    /* Status area: one square per life and a score bar. */
    for (x = 0; x < lives; x++)
        fill_rect(x * 8 + 4, 193, 6, 6, 12);
    x = score / 25;
    if (x < 0)
        x = 0;
    else if (x > MAX_BAR_WIDTH)
        x = MAX_BAR_WIDTH;
    fill_rect(36, 194, x, 4, 9);
}

/* Fold the positions and the score into a running checksum. */
void update_checksum(void)
{
    unsigned sum;
    int i;

    sum = checksum;
    sum = (sum << 5) | (sum >> 11);
    sum ^= (player_y << 8) | player_x;
    sum += (unsigned)score;
    for (i = 0; i < enemy_count; i++)
        sum = sum * 31 + enemies[i].x * MAP_WIDTH + enemies[i].y;
    checksum = sum;
}

/* Result file: "RES", state, score, lives, turn, checksum, map, then a raw copy
 * of the screen. Returns 1 if the file could be opened and closed. */
int write_result(const char *path)
{
    unsigned char line[SCREEN_WIDTH];
    FILE *f;
    int row;

    f = fopen(path, "wb");
    if (f == NULL)
        return 0;
    fwrite("RES", 1, 3, f);
    fwrite(&state, sizeof(state), 1, f);
    fwrite(&score, sizeof(score), 1, f);
    fwrite(&lives, sizeof(lives), 1, f);
    fwrite(&turn, sizeof(turn), 1, f);
    fwrite(&checksum, sizeof(checksum), 1, f);
    fwrite(map, 1, sizeof(map), f);
    for (row = 0; row < SCREEN_HEIGHT; row++) {
        _fmemcpy(line, screen + row * (unsigned)SCREEN_WIDTH, SCREEN_WIDTH);
        fwrite(line, 1, SCREEN_WIDTH, f);
    }
    return fclose(f) == 0;
}

int main(int argc, char **argv)
{
    FILE *f;
    int command, i, ok;

    if (argc != 4) {
        puts("usage: GEMS level commands result");
        return 1;
    }
    if (!load_level(argv[1])) {
        puts("invalid level");
        return 2;
    }
    f = fopen(argv[2], "rb");
    if (f == NULL) {
        puts("cannot read commands");
        return 3;
    }
    set_video_mode(0x13);
    draw_screen();
    while (state == PLAYING && (command = fgetc(f)) != EOF) {
        if (command == '\r' || command == '\n')
            continue;
        turn++;
        move_player(command);
        if (state == PLAYING)
            check_collision();
        if (state == PLAYING) {
            for (i = 0; i < enemy_count; i++)
                move_enemy(&enemies[i]);
            check_collision();
        }
        update_checksum();
        draw_screen();
    }
    fclose(f);
    ok = write_result(argv[3]);
    set_video_mode(3);
    if (!ok)
        return 4;
    printf("score: %ld\n", score);
    return 0;
}
