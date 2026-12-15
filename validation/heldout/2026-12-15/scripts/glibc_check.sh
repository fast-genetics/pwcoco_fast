objdump -T "$PW_BIN" | grep -o 'GLIBC_[0-9.]*' | sort -u -V | tail -3
