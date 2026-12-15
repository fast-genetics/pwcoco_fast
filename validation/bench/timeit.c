/* timeit OUTFILE PROGRAM [ARGS...]: run PROGRAM, wait for it, write "user_s sys_s wall_s maxrss_kb status" to OUTFILE.
 *
 * Why not wait4 in the benchmark script itself: the peak memory that wait4 reports for a child of a large process
 * (a Python interpreter, about 40 MB) never falls below the parent's size at the fork, so every small run would read
 * 40 MB. This launcher is small, so the peak it reports is the program's own.
 * Build: g++ -O2 -x c++ -o timeit timeit.c (or cc -O2) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    pid_t pid = fork();
    if (pid == 0) {
        execvp(argv[2], argv + 2);
        _exit(127);
    }
    int st = 0;
    struct rusage ru;
    wait4(pid, &st, 0, &ru);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    int status = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
    FILE *f = fopen(argv[1], "w");
    if (!f) return 3;
    fprintf(f, "%ld.%06ld %ld.%06ld %.6f %ld %d\n", (long)ru.ru_utime.tv_sec, (long)ru.ru_utime.tv_usec, (long)ru.ru_stime.tv_sec,
            (long)ru.ru_stime.tv_usec, (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9, ru.ru_maxrss, status);
    fclose(f);
    return 0;
}
