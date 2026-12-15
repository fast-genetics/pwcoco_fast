# pwcoco_fast, built from source. From the repository root:
#   docker build -f container/Dockerfile -t pwcoco_fast .
#   docker run --rm -v "$PWD":/data pwcoco_fast --bfile /data/panel --sum_stats1 /data/gwas.txt --sum_stats2 /data/eqtl.txt --out /data/res --log /data/log
FROM rust:1-bookworm AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock rust-toolchain.toml ./
COPY src ./src
# selftest has bundled cases compiled in (their inputs in tests/data, the expected files in src)
COPY tests/data ./tests/data
RUN cargo build --release --locked

FROM debian:bookworm-slim
COPY --from=build /src/target/release/pwcoco_fast /usr/local/bin/pwcoco_fast
ENTRYPOINT ["pwcoco_fast"]
