export default {
  // Keep packages lean: only the add-on itself.
  ignoreFiles: [
    "signed",
    "signed/**",
    "tools",
    "tools/**",
    "tests",
    "tests/**",
    "docs",
    "docs/**",
    "web-ext-artifacts",
    "web-ext-artifacts/**",
    "*.py",
    "*.xpi",
    "*.sh",
    ".amo-credentials",
    ".last_listed_ver",
    "README.md",
    ".web-ext-config.mjs",
  ],
};
