#!/usr/bin/env node
/**
 * Emporion Chronos — dependency license gate.
 *
 * Fails (exit 1) when any of the following holds:
 *
 *  1. An EXCLUDED package (see docs/governance/OSS_LICENSE_INVENTORY.csv,
 *     status=excluded — vectorbt, backtesting.py, pandas-ta, hikyuu, any GPL
 *     code) is declared by any workspace package.json dependency list, or
 *     appears anywhere in the pnpm lockfile.
 *  2. A production dependency (dependencies / optionalDependencies /
 *     peerDependencies) of a workspace package is missing from the inventory.
 *  3. A QUARANTINED package (AGPL etc.) is declared outside the
 *     quarantine-allowed roots (the isolated Node sidecar and the browser
 *     Web Worker packages).
 *
 * Root dev-tooling (the repo toolchain itself) is exempt from the inventory
 * but never from the exclusion list. Python dependencies (requirements
 * files) are scanned for exclusions the same way once they exist.
 */
import { readdirSync, readFileSync, statSync, existsSync } from 'node:fs';
import { join, dirname, normalize, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const INVENTORY_PATH = join(REPO_ROOT, 'docs', 'governance', 'OSS_LICENSE_INVENTORY.csv');
const LOCKFILE_PATH = join(REPO_ROOT, 'pnpm-lock.yaml');

/** Directories allowed to declare quarantined (AGPL) dependencies. */
const QUARANTINE_ALLOWED_ROOTS = ['services/sidecar', 'apps/web'];

const PROD_DEP_FIELDS = ['dependencies', 'optionalDependencies', 'peerDependencies'];
const ALL_DEP_FIELDS = [...PROD_DEP_FIELDS, 'devDependencies'];

/** Parse a CSV file with quoted-field support; returns array of row arrays. */
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = '';
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      row.push(field);
      field = '';
    } else if (ch === '\n') {
      row.push(field);
      rows.push(row);
      row = [];
      field = '';
    } else if (ch !== '\r') {
      field += ch;
    }
  }
  if (field.length > 0 || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows.filter((r) => r.length > 0 && r.some((c) => c.trim() !== ''));
}

function loadInventory() {
  const text = readFileSync(INVENTORY_PATH, 'utf8');
  const rows = parseCsv(text);
  const header = rows[0].map((h) => h.trim().toLowerCase());
  const col = (name) => header.indexOf(name);
  const iPackage = col('package');
  const iStatus = col('status');
  const iLicense = col('license');
  if (iPackage < 0 || iStatus < 0 || iLicense < 0) {
    fail(`inventory ${relative(REPO_ROOT, INVENTORY_PATH)} must have 'package', 'status' and 'license' columns`);
  }
  const inventory = { byName: new Map(), allowed: new Set(), quarantined: new Map(), excluded: new Map() };
  for (const row of rows.slice(1)) {
    const name = (row[iPackage] ?? '').trim();
    const status = (row[iStatus] ?? '').trim().toLowerCase();
    const license = (row[iLicense] ?? '').trim();
    if (!name || !status) continue;
    inventory.byName.set(name, { status, license });
    if (status === 'allowed') inventory.allowed.add(name);
    else if (status === 'quarantined') inventory.quarantined.set(name, license);
    else if (status === 'excluded') inventory.excluded.set(name, license);
    else fail(`inventory row for '${name}' has unknown status '${status}'`);
  }
  return inventory;
}

/** Read the workspace package globs from pnpm-workspace.yaml (simple parser). */
function workspaceGlobs() {
  const path = join(REPO_ROOT, 'pnpm-workspace.yaml');
  if (!existsSync(path)) return [];
  const lines = readFileSync(path, 'utf8').split('\n');
  const globs = [];
  let inPackages = false;
  for (const line of lines) {
    if (/^packages:\s*$/.test(line.trimEnd())) {
      inPackages = true;
      continue;
    }
    if (inPackages) {
      const m = line.match(/^\s*-\s*["']?([^"']+)["']?\s*$/);
      if (m) globs.push(m[1]);
      else if (line.trim() !== '' && !/^\s*#/.test(line)) inPackages = false;
    }
  }
  return globs;
}

/** Expand a glob like "packages/*" against the filesystem (one level or deeper). */
function expandGlob(glob) {
  const starIndex = glob.indexOf('*');
  if (starIndex < 0) return [glob];
  const base = glob.slice(0, starIndex);
  const suffix = glob.slice(starIndex + 1); // e.g. "" or "/src"
  const baseDir = join(REPO_ROOT, base);
  if (!existsSync(baseDir)) return [];
  const out = [];
  for (const entry of readdirSync(baseDir)) {
    const full = join(baseDir, entry);
    if (!statSync(full).isDirectory()) continue;
    if (entry.startsWith('.') || entry === 'node_modules') continue;
    // Return repo-relative paths so callers can re-anchor at REPO_ROOT.
    out.push(normalize(join(base, entry, suffix)));
  }
  return out;
}

/** Find every workspace package.json (excluding node_modules anywhere). */
function findWorkspacePackageManifests() {
  const manifests = [];
  for (const glob of workspaceGlobs()) {
    for (const candidate of expandGlob(glob)) {
      const manifestPath = join(REPO_ROOT, candidate, 'package.json');
      if (existsSync(manifestPath)) manifests.push(manifestPath);
    }
  }
  return manifests;
}

const violations = [];
function fail(message) {
  console.error(`license-check: ${message}`);
  process.exit(1);
}

const inventory = loadInventory();
const manifests = findWorkspacePackageManifests();

for (const manifestPath of manifests) {
  const rel = relative(REPO_ROOT, manifestPath);
  const pkg = JSON.parse(readFileSync(manifestPath, 'utf8'));
  const pkgLabel = `${pkg.name ?? rel} (${rel})`;

  for (const field of ALL_DEP_FIELDS) {
    const deps = pkg[field] ?? {};
    for (const name of Object.keys(deps)) {
      const excluded = inventory.excluded.get(name);
      if (excluded) {
        violations.push(
          `${pkgLabel}: '${name}' (${excluded}) is EXCLUDED by the OSS license inventory — remove it.`,
        );
      }
      const quarantinedLicense = inventory.quarantined.get(name);
      if (quarantinedLicense) {
        const pkgDir = relative(REPO_ROOT, dirname(manifestPath));
        const allowed = QUARANTINE_ALLOWED_ROOTS.some((root) => pkgDir === root || pkgDir.startsWith(`${root}/`));
        if (!allowed) {
          violations.push(
            `${pkgLabel}: quarantined dependency '${name}' (${quarantinedLicense}) is only allowed under ${QUARANTINE_ALLOWED_ROOTS.join(', ')}.`,
          );
        }
      }
      if (PROD_DEP_FIELDS.includes(field) && !inventory.byName.has(name)) {
        violations.push(
          `${pkgLabel}: production dependency '${name}' is not listed in docs/governance/OSS_LICENSE_INVENTORY.csv — add it (allowed) or remove the dependency.`,
        );
      }
    }
  }
}

// Belt-and-braces: the lockfile must never contain an excluded package name.
if (existsSync(LOCKFILE_PATH)) {
  const lockText = readFileSync(LOCKFILE_PATH, 'utf8');
  for (const [name, license] of inventory.excluded) {
    if (lockText.includes(name)) {
      violations.push(
        `pnpm-lock.yaml mentions excluded package '${name}' (${license}) — purge it from the dependency tree.`,
      );
    }
  }
}

if (violations.length > 0) {
  console.error(`license-check: ${violations.length} violation(s):`);
  for (const v of violations) console.error(`  - ${v}`);
  process.exit(1);
}

console.log(
  `license-check: OK — ${inventory.allowed.size} allowed, ${inventory.quarantined.size} quarantined, ` +
    `${inventory.excluded.size} excluded; ${manifests.length} workspace manifest(s) checked.`,
);
