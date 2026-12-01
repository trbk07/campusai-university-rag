// Build the existing vanilla admissions UI only. No model, answer or credential.
import {createHash} from 'node:crypto';
import {existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync} from 'node:fs';
import {isIP} from 'node:net';
import {dirname, isAbsolute, relative, resolve, join} from 'node:path';
import {fileURLToPath} from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const args = process.argv.slice(2);
const options = {output: 'dist', 'api-origin': process.env.CAMPUSAI_API_ORIGIN};
for (let i = 0; i < args.length; i += 2) {
  const key = args[i]?.replace(/^--/, '');
  if (!['output', 'api-origin'].includes(key) || !args[i + 1]) throw new Error('invalid_build_arguments');
  options[key] = args[i + 1];
}
const api = options['api-origin'];
let parsed;
try { parsed = new URL(api); } catch { throw new Error('exact_https_api_origin_required'); }
const hostname = parsed.hostname.replace(/^\[|\]$/g, '');
const dnsName = hostname.length <= 253 && hostname.split('.').every(label =>
  /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label));
if (parsed.protocol !== 'https:' || parsed.origin !== api || !(isIP(hostname) || dnsName)) {
  throw new Error('exact_https_api_origin_required');
}
const output = resolve(options.output);
const inside = (parent, child) => {
  const part = relative(parent, child);
  return part !== '' && !isAbsolute(part) && part !== '..' && !part.startsWith('../') && !part.startsWith('..\\');
};
if (!inside(root, output)) {
  throw new Error('output_must_stay_inside_checkout');
}
if (existsSync(output)) throw new Error('output_exists_preserve_previous_build');
if (existsSync(output + '.build.json')) throw new Error('manifest_exists_preserve_previous_build');
let ancestor = dirname(output);
while (!existsSync(ancestor)) ancestor = dirname(ancestor);
const physicalRoot = realpathSync(root);
const physicalAncestor = realpathSync(ancestor);
if (physicalAncestor !== physicalRoot && !inside(physicalRoot, physicalAncestor)) {
  throw new Error('output_must_stay_inside_checkout');
}
const sources = {
  'index.html': 'src/campusai/ui/pages/admissions.html',
  'uet-assets/admissions.css': 'src/campusai/ui/styles/admissions.css',
  'uet-assets/admissions.js': 'src/campusai/ui/scripts/admissions.js',
};
const files = {};
const payloads = {};
for (const [destination, source] of Object.entries(sources)) {
  const original = readFileSync(join(root, source));
  let payload = original;
  if (destination === 'index.html') {
    const html = original.toString('utf8');
    if (html.split('<html lang="vi">').length !== 2) throw new Error('unexpected_html_root');
    const imgAllow = "'self' data: https://uet.vnu.edu.vn https://tuyensinh.uet.vnu.edu.vn https://fit.uet.vnu.edu.vn https://fet.uet.vnu.edu.vn https://fema.uet.vnu.edu.vn https://vnu.edu.vn https://www.vnu.edu.vn https://2679558515.e.cdneverest.net https://2489013871.e.cdneverest.net";
    const policy = `default-src 'self'; connect-src 'self' ${api}; script-src 'self'; style-src 'self'; img-src ${imgAllow}; object-src 'none'; base-uri 'none'; form-action 'none'`;
    payload = Buffer.from(html.replace('<html lang="vi">', `<html lang="vi" data-api-origin="${api}">`)
      .replace('<meta charset="utf-8">', `<meta charset="utf-8">\n  <meta http-equiv="Content-Security-Policy" content="${policy}">`));
  }
  payloads[destination] = payload;
  files[destination] = {source, source_sha256: createHash('sha256').update(original).digest('hex'),
    sha256: createHash('sha256').update(payload).digest('hex'), bytes: payload.length};
}
for (const [name, payload] of Object.entries(payloads)) {
  mkdirSync(dirname(join(output, name)), {recursive: true});
  writeFileSync(join(output, name), payload, {flag: 'wx'});
}
const manifest = {kind: 'uet_static_frontend_build', api_origin: api, files,
  deployed: false, inference_verified: false, secrets_included: false};
// Sibling evidence stays outside Vercel's served output directory.
writeFileSync(output + '.build.json', JSON.stringify(manifest, null, 2) + '\n', {flag: 'wx'});
console.log(JSON.stringify(manifest));
