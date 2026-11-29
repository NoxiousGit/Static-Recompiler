/* Test transport and timing only. All translated semantics are in generated LLVM IR. */
#include <inttypes.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct {
    uint32_t r[16];
    uint32_t cpsr;
    uint8_t memory[64];
} State;

_Static_assert(sizeof(State) == 132, "state layout mismatch");
extern int translated(State *state);

static int check_rejections(State sample) {
    State invalid = sample;
    invalid.r[3] = 0x1fff8;
    if (translated(&invalid) != 1) return 1;
    invalid = sample;
    invalid.r[3]++;
    if (translated(&invalid) != 1) return 2;
    invalid = sample;
    invalid.r[2] &= ~1U;
    if (translated(&invalid) != 2) return 3;
    invalid = sample;
    invalid.r[2] += 2;
    if (translated(&invalid) != 2) return 4;
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 3) return 1;
    FILE *input = fopen(argv[1], "rb");
    FILE *output = fopen(argv[2], "wb");
    if (!input || !output) return 2;

    State state, sample;
    size_t count = 0, bytes;
    while ((bytes = fread(&state, 1, sizeof state, input)) != 0) {
        if (bytes != sizeof state) return 3;
        if (count == 0) sample = state;
        int status = translated(&state);
        if (status != 0) {
            fprintf(stderr, "translation status %d at case %zu\n", status, count);
            return 4;
        }
        if (fwrite(&state, sizeof state, 1, output) != 1) return 5;
        ++count;
    }
    if (ferror(input) || fclose(input) || fclose(output) || !count) return 6;
    int rejected = check_rejections(sample);
    if (rejected) {
        fprintf(stderr, "failed rejection check %d\n", rejected);
        return 7;
    }

    enum { repetitions = 1000000 };
    struct timespec start, end;
    uint32_t checksum = 0;
    for (int i = 0; i < 10000; ++i) {
        state = sample;
        state.r[0] = (uint32_t)i;
        if (translated(&state) != 0) return 8;
        checksum += state.r[0];
    }
    if (clock_gettime(CLOCK_MONOTONIC, &start)) return 9;
    for (int i = 0; i < repetitions; ++i) {
        state = sample;
        state.r[0] = (uint32_t)i;
        if (translated(&state) != 0) return 8;
        checksum += state.r[0];
    }
    if (clock_gettime(CLOCK_MONOTONIC, &end)) return 9;
    double seconds = (end.tv_sec - start.tv_sec) + (end.tv_nsec - start.tv_nsec) * 1e-9;
    printf("records=%zu rejection_checks=4 iterations=%d elapsed_s=%.9f ns_per_case=%.3f checksum=%" PRIu32 "\n",
           count, repetitions, seconds, seconds * 1e9 / repetitions, checksum);
    return 0;
}

