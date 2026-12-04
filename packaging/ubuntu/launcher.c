/* Nautilus can launch a native executable directly after extracting the archive. */
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char script[PATH_MAX];
    ssize_t size = readlink("/proc/self/exe", script, sizeof(script) - 1);
    if (size < 0 || (size_t)size >= sizeof(script) - sizeof("/window.py")) return 1;
    script[size] = '\0';
    strcpy(strrchr(script, '/'), "/window.py");
    char **args = calloc((size_t)argc + 3, sizeof(*args));
    if (!args) return 1;
    args[0] = "/usr/bin/python3";  /* Ubuntu Desktop owns the matching GTK bindings. */
    args[1] = "-I";
    args[2] = script;
    for (int i = 1; i < argc; ++i) args[i + 2] = argv[i];
    execv(args[0], args);
    perror(args[0]);
    return 1;
}
