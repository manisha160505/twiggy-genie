import type { NextConfig } from "next";

const config: NextConfig = {
  output: "standalone",
  // Compression would hold back streamed chat text until a block fills up.
  compress: false,
};

export default config;
