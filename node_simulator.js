#!/usr/bin/env node
"use strict";

const crypto = require("crypto");

const APP_VER = "1.43.139";
const PLATFORM = "4330701";
const ENCRYPT_VER = "8.1";
const SDTFROM = "4330701";
const BASE_PAGE_URL = "https://w.yangshipin.cn/";
const MAGIC = "mg3c3b04ba";
const AES_KEY = Buffer.from("4E2918885FD98109869D14E0231A0BF4", "hex");
const AES_IV = Buffer.from("16B17E519DDD0CE5B79D7A63A4DD801C", "hex");
const UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36";

function parseArgs(argv) {
  const out = { input: "", defn: "auto", dryRun: false };
  for (let i = 2; i < argv.length; i += 1) {
    const a = argv[i];
    if (!a.startsWith("--")) continue;
    const k = a.slice(2);
    const next = argv[i + 1];
    if (k === "dry-run") {
      out.dryRun = true;
      continue;
    }
    if (next === undefined || next.startsWith("--")) continue;
    if (k === "input") out.input = next;
    if (k === "defn") out.defn = next;
    i += 1;
  }
  if (!out.input) throw new Error("请传 --input（vid 或 URL）");
  return out;
}

function parseVid(input) {
  if (/^[a-z0-9]{8,}$/.test(input)) return input;
  const m = input.match(/vid=([a-z0-9]{8,})/);
  if (m) return m[1];
  throw new Error("未解析到 vid");
}

function signed32(n) {
  return n > 0x7fffffff ? n - 0x100000000 : n;
}

function getQn(text) {
  let v = 0;
  for (const ch of text) {
    v = ((v << 5) - v + ch.charCodeAt(0)) >>> 0;
  }
  return signed32(v);
}

function makeCkey(vid, tm, appVer, guid, platform) {
  const src =
    `|${vid}|${tm}|${MAGIC}|${appVer}|${guid}|${platform}|${BASE_PAGE_URL}|` +
    "mozilla/5.0 (windows nt ||Mozilla|Netscape|Win32|";
  const payload = `|${getQn(src)}${src}`;
  const cipher = crypto.createCipheriv("aes-128-cbc", AES_KEY, AES_IV);
  const encrypted = Buffer.concat([cipher.update(payload, "utf8"), cipher.final()]);
  return "--01" + encrypted.toString("hex").toUpperCase();
}

function randToken(n = 12) {
  const alpha = "abcdefghijklmnopqrstuvwxyz0123456789";
  let s = "";
  for (let i = 0; i < n; i += 1) s += alpha[Math.floor(Math.random() * alpha.length)];
  return s;
}

function makeGuid() {
  return `${Date.now().toString(36)}_${randToken(12)}`;
}

function makeFlowid() {
  return `${Date.now().toString(36)}_${randToken(12)}`;
}

function buildPlayvinfoUrl(vid, guid, flowid, defn) {
  const tm = String(Math.floor(Date.now() / 1000));
  const cKey = makeCkey(vid, tm, APP_VER, guid, PLATFORM);
  const q = new URLSearchParams({
    callback: "jsonp1",
    guid,
    platform: PLATFORM,
    vid,
    defn,
    charge: "0",
    defaultfmt: "auto",
    otype: "json",
    defnpayver: "1",
    appVer: APP_VER,
    sphttps: "1",
    sphls: "1",
    spwm: "4",
    dtype: "1",
    defsrc: defn === "auto" ? "1" : "2",
    encryptVer: ENCRYPT_VER,
    sdtfrom: SDTFROM,
    cKey,
    panoramic: "false",
    flowid,
  });
  return { url: `https://playvv.yangshipin.cn/playvinfo?${q.toString()}`, cKey, tm };
}

function parseJsonp(text) {
  const m = text.match(/\((\{.*\})\)\s*$/);
  if (!m) throw new Error(`JSONP 解析失败: ${text.slice(0, 120)}`);
  return JSON.parse(m[1]);
}

async function main() {
  const args = parseArgs(process.argv);
  const vid = parseVid(args.input);
  const guid = makeGuid();
  const flowid = makeFlowid();
  const { url, cKey, tm } = buildPlayvinfoUrl(vid, guid, flowid, args.defn);
  const res = await fetch(url, { headers: { "User-Agent": UA, Referer: BASE_PAGE_URL } });
  const body = await res.text();
  const data = parseJsonp(body);
  const vi = data?.vl?.vi?.[0];
  if (!vi) throw new Error(`playvinfo 返回异常: ${body.slice(0, 200)}`);
  const mp4 = `${vi.ul.ui[0].url}${vi.fn}?vkey=${vi.fvkey}`;

  console.log("=== Node.js 模拟查看流程 ===");
  console.log("vid:", vid);
  console.log("tm:", tm);
  console.log("cKey:", cKey);
  console.log("title:", vi.ti);
  console.log("playable mp4:", mp4);
  if (args.dryRun) return;
}

main().catch((err) => {
  console.error("执行失败:", err.message);
  process.exitCode = 1;
});
