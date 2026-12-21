FROM lmsysorg/sglang@sha256:f7876bef696ccf9cf75a2bf7ccb82970f5fac577f082fb8ca95c9a59d2160eb5

LABEL org.opencontainers.image.title="Xiangongyun H3 Ref2VA runtime" \
      org.opencontainers.image.base.name="lmsysorg/sglang:v0.5.23" \
      org.opencontainers.image.base.digest="sha256:f7876bef696ccf9cf75a2bf7ccb82970f5fac577f082fb8ca95c9a59d2160eb5"

COPY --chmod=0555 serve-ref2va.sh /usr/local/bin/serve-ref2va
RUN command -v sglang && command -v ffmpeg && command -v ffprobe

# The future authenticated gateway connects over loopback; do not map this port.
ENTRYPOINT ["/usr/local/bin/serve-ref2va"]
