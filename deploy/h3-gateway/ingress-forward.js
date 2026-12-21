#!/usr/bin/env node
// Loopback-only forward to the dedicated Xiangongyun Pinngoo instance.
// The bound image exposes ComfyUI through the platform per-instance container
// ingress. The upstream host is derived only from the dedicated instance id;
// never accept a caller-supplied upstream address and never expose 18188.
"use strict";

const http = require("node:http");

const LISTEN_HOST = "127.0.0.1";
const LISTEN_PORT = 18188;
const UPSTREAM_SUFFIX = "-8188.container.x-gpu.com";
const INSTANCE_PATTERN = /^[a-z0-9][a-z0-9-]{0,49}$/;

function upstreamHost(instance) {
  if (
    typeof instance !== "string" ||
    !INSTANCE_PATTERN.test(instance) ||
    instance === "offline-1"
  ) {
    throw new Error("H3_XGY_INSTANCE missing or invalid");
  }
  return `${instance}${UPSTREAM_SUFFIX}`;
}

function main() {
  let target;
  try {
    target = upstreamHost(process.env.H3_XGY_INSTANCE);
  } catch (error) {
    process.stderr.write(`h3-gateway-ingress-forward: ${error.message}\n`);
    process.exit(1);
  }

  const server = http.createServer((req, res) => {
    const upstream = http.request(
      {
        host: target,
        port: 80,
        method: req.method,
        path: req.url,
        headers: { ...req.headers, host: target },
        timeout: 300000,
      },
      (up) => {
        res.writeHead(up.statusCode || 502, up.headers);
        up.pipe(res);
      },
    );
    upstream.on("timeout", () => upstream.destroy());
    upstream.on("error", () => {
      if (!res.headersSent) {
        res.writeHead(502, { "content-type": "text/plain; charset=utf-8" });
      }
      res.end("upstream unavailable");
    });
    req.on("error", () => upstream.destroy());
    req.pipe(upstream);
  });
  server.on("clientError", (_error, socket) => socket.destroy());
  server.on("error", (error) => {
    process.stderr.write(
      `h3-gateway-ingress-forward: ${error.code || "listen error"}\n`,
    );
    process.exit(1);
  });
  server.listen(LISTEN_PORT, LISTEN_HOST, () => {
    process.stdout.write(
      `h3-gateway-ingress-forward listening on http://${LISTEN_HOST}:${LISTEN_PORT}\n`,
    );
  });
}

if (require.main === module) main();
module.exports = { upstreamHost };
