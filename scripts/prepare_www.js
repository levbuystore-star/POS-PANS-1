const fs = require("fs");
const path = require("path");

const rootDir = path.resolve(__dirname, "..");
const srcDir = path.join(rootDir, "frontend");
const outDir = path.join(rootDir, "www");

if (!fs.existsSync(srcDir)) {
  console.error("ERROR: frontend/ directory not found.");
  process.exit(1);
}

fs.rmSync(outDir, { recursive: true, force: true });
fs.mkdirSync(outDir, { recursive: true });

function copyAndRewrite(src, dest) {
  const entries = fs.readdirSync(src, { withFileTypes: true });
  for (const entry of entries) {
    const srcPath = path.join(src, entry.name);
    const destPath = path.join(dest, entry.name);
    if (entry.isDirectory()) {
      fs.mkdirSync(destPath, { recursive: true });
      copyAndRewrite(srcPath, destPath);
    } else if (entry.name.endsWith(".html") || entry.name.endsWith(".css") || entry.name.endsWith(".js")) {
      let content = fs.readFileSync(srcPath, "utf8");
      content = content.replace(/\/static\//g, "./");
      fs.writeFileSync(destPath, content, "utf8");
    } else {
      fs.copyFileSync(srcPath, destPath);
    }
  }
}

copyAndRewrite(srcDir, outDir);
console.log("Prepared www/ successfully from frontend/ with rewritten ./ asset paths.");
