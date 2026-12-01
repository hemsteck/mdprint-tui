# Parser Notes

The scanner is small and does exactly one thing well.

```c
/* SCANFENCE marker lives in this comment once */
static int scan_line(FILE *in, char *buf, int cap) {
    int n = 0, ch;
    while (n < cap - 1 && (ch = fgetc(in)) != EOF) {
        if (ch == '\n') break;
        buf[n++] = (char)ch;
    }
    buf[n] = '\0';
    return n;
}
```

It returns the number of characters stored, excluding the terminator.
The caller owns the buffer and must pass its capacity.
