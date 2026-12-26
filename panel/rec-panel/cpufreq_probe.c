/* 探针 (2026-12-25, 只读): 用已知周期数的循环量实际主频. 整数: 4 条独立加法链, 约 1 周期/次; 浮点: 1 条相关乘法链, A76 上乘法延迟约 3 周期. */
#include <stdint.h>
#include <stdio.h>
#include <time.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + 1e-9 * t.tv_nsec; }
int main(void) {
    uint64_t a = 1, b = 2, c = 3, d = 4, i;
    const uint64_t N = 1000000000ULL;
    double x = 1.0000001, y = 1.0, t0, t1, t2, t3;
    t0 = now();
    for (i = 0; i < N; i++) { a += i; b += i; c += i; d += i; }
    t1 = now();
    for (i = 0; i < N / 4; i++) { y = y * x; }
    t3 = now();
    printf("int %.2f ns/iter => about %.0f MHz if 1 cycle/iter\n", (t1 - t0) / N * 1e9, 1e9 * N / (t1 - t0) / 1e6);
    printf("fp  %.2f ns/mul  => about %.0f MHz if 3-cycle latency\n", (t3 - t1) / (N / 4) * 1e9, 3e9 * (N / 4) / (t3 - t1) / 1e6);
    printf("%llu %llu %llu %llu %.15f\n", (unsigned long long)a, (unsigned long long)b, (unsigned long long)c, (unsigned long long)d, y);
    return 0;
}
