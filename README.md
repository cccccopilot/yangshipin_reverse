# yangshipin_reverse

目标：对 `https://w.yangshipin.cn/video?type=0&vid=f000099kcsx` 做“签名参数还原 + 可播放链接提取 + 下载”。

本目录提供：

- `node_simulator.js`：Node.js 模拟网页请求过程（生成 `cKey`，拿到可播放 mp4）。
- `downloader.py`：最终下载脚本（Python 调用，自动生成 `cKey` 并下载）。

---

## 已还原的关键点

- 核心接口：`https://playvv.yangshipin.cn/playvinfo`
- 关键参数：
  - `vid`
  - `guid`
  - `flowid`
  - `platform=4330701`
  - `appVer=1.43.139`
  - `encryptVer=8.1`
  - `cKey`（AES-CBC 生成）

`cKey` 算法（web, encryptVer=8.1）：

1. 拼接字符串：

```text
Fn = |{vid}|{tm}|mg3c3b04ba|{appVer}|{guid}|{platform}|https://w.yangshipin.cn/|mozilla/5.0 (windows nt ||Mozilla|Netscape|Win32|
```

2. 计算 `qn`（32 位有符号）：

```text
qn = hash32(Fn), 其中：
result = (result << 5) - result + ord(ch)
每步保留 0xFFFFFFFF，最后转 int32
```

3. 组装待加密文本：

```text
Yn = |{qn}{Fn}
```

4. AES-CBC-PKCS7：

- key(hex): `4E2918885FD98109869D14E0231A0BF4`
- iv(hex): `16B17E519DDD0CE5B79D7A63A4DD801C`

5. 输出：

```text
cKey = "--01" + HEX_UPPER(AES_CBC(Yn))
```

---

## Node.js 模拟（查看过程）

```bash
node node_simulator.js --input "https://w.yangshipin.cn/video?type=0&vid=f000099kcsx" --dry-run
```

输出会包含：

- 生成的 `cKey`
- 视频标题
- 可播放 mp4 直链（`base + fn + ?vkey=...`）

---

## Python 最终下载

先安装依赖：

```bash
pip install -r requirements.txt
```

下载：

```bash
python downloader.py --input "https://w.yangshipin.cn/video?type=0&vid=f000099kcsx"
```

可选参数：

- `--defn auto|hd|shd|fhd`：清晰度请求（默认 `auto`）
- `--out-dir <目录>`：输出目录
- `--filename <文件名>`：输出文件名
- `--dry-run`：仅输出签名和可播放链接，不下载

下载后输出：

- `<out-dir>/<vid>.mp4`
- `<out-dir>/<vid>.meta.json`（含请求参数、`cKey`、播放链接）

