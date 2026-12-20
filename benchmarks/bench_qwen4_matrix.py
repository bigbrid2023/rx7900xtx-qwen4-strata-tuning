#!/usr/bin/env python3
"""Qwen4-35B-A3B cross-platform benchmark matrix (Conv/Struct/Prose, 4K/16K Prefill, 8K/16K NIAH, 5Q Arith Gate, JSON Tool Gate). Stdlib only."""

import argparse
import json
import random
import re
import time
import urllib.error
import urllib.request
from pathlib import Path


TIMING_KEYS = (
    "prompt_per_second",
    "predicted_per_second",
    "decode_windows",
    "decode_window_tokens",
)
NEEDLES = {
    "ALPHA": "ALPHA-7429",
    "BETA": "BETA-3185",
    "GAMMA": "GAMMA-9064",
}


def estimate_tokens(text):
    """A deterministic rough token estimate: CJK ~1 token, ASCII ~0.25."""
    total = 0.0
    for char in text:
        if char.isspace():
            continue
        total += 1.0 if ord(char) > 127 else 0.25
    return int(round(total))


def mean(values):
    numbers = [value for value in values if isinstance(value, (int, float))]
    if not numbers:
        return None
    return sum(numbers) / len(numbers)


def mixed_unit(index):
    return (
        f"第 {index} 条技术记录：请检查中文上下文中的约束、异常与代码边界。\n"
        f"def validate_{index}(value):\n"
        f"    if value is None:\n"
        f"        raise ValueError('record_{index}')\n"
        f"    return value.strip()\n"
    )


def make_mixed_prompt(target_tokens, nonce):
    header = f"nonce={nonce}\n以下是确定性的中文与 Python 代码混合语料，请继续分析。\n"
    parts = [header]
    total = estimate_tokens(header)
    index = 0
    while total < target_tokens:
        unit = mixed_unit(index)
        parts.append(unit)
        total += estimate_tokens(unit)
        index += 1
    return "".join(parts)


def distractor_block(target_tokens, tag):
    parts = []
    total = 0
    index = 0
    while total < target_tokens:
        unit = (
            f"[{tag}-{index}] 干扰段落：这是用于测试长上下文精确检索的普通技术文字，"
            f"不应被误判为密钥。代码占位符 value_{index} = '{index:06d}'；\n"
        )
        parts.append(unit)
        total += estimate_tokens(unit)
        index += 1
    return "".join(parts)


def make_niah_prompt(target_tokens, nonce):
    # The three needles are placed at approximately 10%, 50%, and 90% depth.
    context = [f"nonce={nonce}\n"]
    context.append(distractor_block(int(target_tokens * 0.10), "prefix"))
    context.append("隐藏密钥一：ALPHA-7429\n")
    context.append(distractor_block(int(target_tokens * 0.40), "middle-a"))
    context.append("隐藏密钥二：BETA-3185\n")
    context.append(distractor_block(int(target_tokens * 0.40), "middle-b"))
    context.append("隐藏密钥三：GAMMA-9064\n")
    context.append(distractor_block(int(target_tokens * 0.10), "suffix"))
    instruction = (
        "\n请从上下文中找出三个完全匹配的密钥。只输出一个严格的 JSON 对象，"
        "不要Markdown、不要代码围栏、不要额外文字。格式为："
        '{"ALPHA":"ALPHA-7429","BETA":"BETA-3185","GAMMA":"GAMMA-9064"}。\n'
    )
    return "长上下文检索任务，以下是干扰文本：\n<context>\n" + "".join(context) + "</context>" + instruction


def validate_needles(text):
    result = {
        "ok": False,
        "hit_count": 0,
        "hits": {},
        "exact_key_set": False,
        "parsed": None,
        "error": None,
    }
    try:
        parsed = json.loads(text.strip())
    except (TypeError, ValueError) as exc:
        result["error"] = f"不是严格 JSON: {exc}"
        return result
    result["parsed"] = parsed
    if not isinstance(parsed, dict):
        result["error"] = "JSON 顶层不是对象"
        return result
    result["hits"] = {
        key: parsed.get(key) == expected for key, expected in NEEDLES.items()
    }
    result["hit_count"] = sum(1 for hit in result["hits"].values() if hit)
    result["exact_key_set"] = set(parsed.keys()) == set(NEEDLES)
    result["ok"] = result["hit_count"] == 3 and result["exact_key_set"]
    if not result["ok"] and result["error"] is None:
        result["error"] = "密钥命中数或 JSON 键集合不符合 3/3 严格门禁"
    return result


class Bench:
    def __init__(self, base_url, model, profile, out_dir, skip_niah):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.profile = profile
        self.out_dir = Path(out_dir)
        self.skip_niah = skip_niah
        self.random = random.SystemRandom()
        self.nonce_counter = 0

    def nonce(self):
        self.nonce_counter += 1
        return f"{self.random.getrandbits(64):016x}-{self.nonce_counter:04d}"

    def request(self, path, payload=None):
        url = self.base_url + path
        data = None
        method = "GET"
        headers = {"Accept": "application/json, text/plain, */*"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            method = "POST"
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=600) as response:
                raw = response.read().decode("utf-8", errors="replace")
                status = response.status
            wall = time.perf_counter() - started
            try:
                parsed = json.loads(raw) if raw.strip() else None
            except ValueError:
                parsed = None
            return {
                "ok": True,
                "http_status": status,
                "raw": raw,
                "json": parsed,
                "wall_s": wall,
                "error": None,
            }
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            return {
                "ok": False,
                "http_status": exc.code,
                "raw": raw,
                "json": None,
                "wall_s": time.perf_counter() - started,
                "error": f"HTTP {exc.code}: {raw}",
            }
        except Exception as exc:
            return {
                "ok": False,
                "http_status": None,
                "raw": "",
                "json": None,
                "wall_s": time.perf_counter() - started,
                "error": str(exc),
            }

    def chat_payload(self, prompt, max_tokens, temperature, stream):
        return {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }

    def normalize_chat(self, obj, wall_s, ttft_s, ok=True, http_status=200,
                       error=None, stream_fallback=False):
        if not isinstance(obj, dict):
            obj = {}
        content = ""
        choices = obj.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            choice = choices[0]
            message = choice.get("message")
            delta = choice.get("delta")
            if isinstance(message, dict):
                content = message.get("content") or ""
            elif isinstance(delta, dict):
                content = delta.get("content") or ""
        usage = obj.get("usage") if isinstance(obj.get("usage"), dict) else None
        timings = obj.get("timings") if isinstance(obj.get("timings"), dict) else {}
        else_timings = dict(timings)
        for key in TIMING_KEYS:
            if key in obj:
                else_timings[key] = obj[key]
        completion_tokens = None
        prompt_tokens = None
        if usage:
            completion_tokens = usage.get("completion_tokens")
            if completion_tokens is None:
                completion_tokens = usage.get("output_tokens")
            prompt_tokens = usage.get("prompt_tokens")
        wall_tok_s = None
        if completion_tokens is not None and wall_s > 0:
            wall_tok_s = completion_tokens / wall_s
        return {
            "ok": ok,
            "http_status": http_status,
            "content": content,
            "usage": usage,
            "timings": else_timings,
            "wall_s": wall_s,
            "ttft_s": ttft_s,
            "wall_tok_s": wall_tok_s,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "stream_fallback": stream_fallback,
            "error": error,
        }

    def chat_once(self, prompt, max_tokens=256, temperature=0):
        response = self.request(
            "/v1/chat/completions",
            self.chat_payload(prompt, max_tokens, temperature, False),
        )
        if not response["ok"]:
            return self.normalize_chat(
                response["json"], response["wall_s"], response["wall_s"],
                ok=False, http_status=response["http_status"],
                error=response["error"], stream_fallback=True,
            )
        # A non-streaming response has no separate first-token timestamp.
        return self.normalize_chat(
            response["json"], response["wall_s"], response["wall_s"],
            http_status=response["http_status"], stream_fallback=True,
        )

    def chat_stream(self, prompt, max_tokens=256, temperature=0):
        payload = self.chat_payload(prompt, max_tokens, temperature, True)
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/v1/chat/completions",
            data=data,
            headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            method="POST",
        )
        started = time.perf_counter()
        content_parts = []
        usage = None
        timings = {}
        ttft = None
        status = None
        error = None
        chunks = 0
        try:
            with urllib.request.urlopen(req, timeout=600) as response:
                status = response.status
                for raw_line in response:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    if line.startswith("data:"):
                        line = line[5:].strip()
                    elif not line.startswith("{"):
                        continue
                    if line == "[DONE]":
                        break
                    try:
                        chunk = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(chunk, dict):
                        continue
                    chunks += 1
                    if isinstance(chunk.get("usage"), dict):
                        usage = chunk["usage"]
                    if isinstance(chunk.get("timings"), dict):
                        timings.update(chunk["timings"])
                    for key in TIMING_KEYS:
                        if key in chunk:
                            timings[key] = chunk[key]
                    choices = chunk.get("choices")
                    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
                        delta = choices[0].get("delta")
                        if isinstance(delta, dict) and delta.get("content"):
                            content_parts.append(delta["content"])
                            if ttft is None:
                                ttft = time.perf_counter() - started
        except urllib.error.HTTPError as exc:
            error = f"HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')}"
            status = exc.code
        except Exception as exc:
            error = str(exc)
        wall = time.perf_counter() - started
        if error is not None or status != 200:
            return self.normalize_chat(
                None, wall, wall, ok=False, http_status=status, error=error,
            )
        synthetic = {
            "choices": [{"delta": {"content": "".join(content_parts)}}],
            "usage": usage,
            "timings": timings,
        }
        result = self.normalize_chat(
            synthetic, wall, ttft if ttft is not None else wall,
            http_status=status,
        )
        result["stream_chunks"] = chunks
        return result

    def chat(self, prompt, max_tokens=256, temperature=0):
        streamed = self.chat_stream(prompt, max_tokens, temperature)
        if streamed["ok"]:
            return streamed
        fallback = self.chat_once(prompt, max_tokens, temperature)
        fallback["stream_error"] = streamed.get("error")
        return fallback

    def probe(self):
        return {
            "health": self.request("/health"),
            "models": self.request("/v1/models"),
        }

    def resolve_model(self, probe):
        if self.model != "auto":
            return self.model
        models = probe["models"].get("json")
        if isinstance(models, dict) and isinstance(models.get("data"), list):
            for item in models["data"]:
                if isinstance(item, dict) and item.get("id"):
                    return item["id"]
        raise RuntimeError("无法从 /v1/models 获取第一个 model id")

    def run_decode(self):
        scenarios = {
            "conv": "请用技术问答形式解释：为什么 NVFP4 量化需要校准数据？简明回答。",
            "struct": "请生成严格 JSON：包含名称、语言和可运行 Python 函数的对象，不要输出其他文字。",
            "prose": "请用中文写一段约 200 字的技术长段落，解释本地推理中内存带宽对 decode 的影响。",
        }
        output = {}
        for name, prompt in scenarios.items():
            warmup = self.chat(prompt, max_tokens=256, temperature=0)
            runs = [
                self.chat(prompt, max_tokens=256, temperature=0),
                self.chat(prompt, max_tokens=256, temperature=0),
            ]
            mean_values = {
                "wall_s": mean([run["wall_s"] for run in runs]),
                "ttft_s": mean([run["ttft_s"] for run in runs]),
                "wall_tok_s": mean([run["wall_tok_s"] for run in runs]),
            }
            for key in TIMING_KEYS:
                mean_values[key] = mean([
                    run["timings"].get(key) for run in runs
                ])
            output[name] = {
                "prompt": prompt,
                "warmup": warmup,
                "runs": runs,
                "mean": mean_values,
            }
        return output

    def run_prefill(self):
        output = {}
        for target in (4096, 16384):
            nonce = self.nonce()
            prompt = make_mixed_prompt(target, nonce)
            approx_tokens = estimate_tokens(prompt)
            response = self.chat(prompt, max_tokens=16, temperature=0)
            timings = response["timings"]
            prefill_tok_s = timings.get("prompt_per_second")
            prompt_tokens = response.get("prompt_tokens") or approx_tokens
            if prefill_tok_s is None and response.get("ttft_s", 0) > 0:
                prefill_tok_s = prompt_tokens / response["ttft_s"]
            output[str(target)] = {
                "target_tokens": target,
                "prompt_approx_tokens": approx_tokens,
                "nonce": nonce,
                "prompt": prompt,
                "response": response,
                "prefill_tok_s": prefill_tok_s,
                "ttft_s": response["ttft_s"],
            }
        return output

    def run_niah(self):
        if self.skip_niah:
            return {"skipped": True}
        output = {}
        for target in (8192, 16384):
            nonce = self.nonce()
            prompt = make_niah_prompt(target, nonce)
            response = self.chat(prompt, max_tokens=128, temperature=0)
            validation = validate_needles(response["content"])
            output[str(target)] = {
                "target_tokens": target,
                "prompt_approx_tokens": estimate_tokens(prompt),
                "nonce": nonce,
                "needle_depths": {"ALPHA": 0.10, "BETA": 0.50, "GAMMA": 0.90},
                "expected": NEEDLES,
                "prompt": prompt,
                "response": response,
                "validation": validation,
            }
        return output

    def metrics(self):
        response = self.request("/metrics")
        raw = response.get("raw", "")
        key_lines = [
            line for line in raw.splitlines()
            if re.search(r"hit|pcie|kv|parking", line, re.IGNORECASE)
        ]
        return {
            "ok": response["ok"],
            "http_status": response["http_status"],
            "error": response["error"],
            "key_lines": key_lines,
            "raw": raw,
        }


def fmt(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def markdown_report(report):
    lines = [
        f"# 5060 Ti benchmark — {report['profile']}",
        "",
        f"- Base URL: `{report['base_url']}`",
        f"- Model: `{report['model']}`",
        f"- Generated: {report['generated_at']}",
        "- TTFT uses streaming first content token when available; non-streaming fallback uses total wall time.",
        "",
        "## Probe",
        "",
        f"- /health: {report['probe']['health']['http_status']} {report['probe']['health']['error'] or 'OK'}",
        f"- /v1/models: {report['probe']['models']['http_status']} {report['probe']['models']['error'] or 'OK'}",
        "",
        "## Decode (warmup 1 + measured 2; values are means)",
        "",
        "| scenario | wall s | TTFT s | wall tok/s | prompt tok/s | predicted tok/s | decode windows | window tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, item in report.get("decode", {}).items():
        values = item["mean"]
        lines.append(
            f"| {name} | {fmt(values['wall_s'])} | {fmt(values['ttft_s'])} | "
            f"{fmt(values['wall_tok_s'])} | {fmt(values['prompt_per_second'])} | "
            f"{fmt(values['predicted_per_second'])} | {fmt(values['decode_windows'])} | "
            f"{fmt(values['decode_window_tokens'])} |"
        )
    lines.extend(["", "## Prefill", "", "| target | approx prompt tokens | prefill tok/s | TTFT s |", "|---:|---:|---:|---:|"])
    for target, item in report.get("prefill", {}).items():
        lines.append(f"| {target} | {item['prompt_approx_tokens']} | {fmt(item['prefill_tok_s'])} | {fmt(item['ttft_s'])} |")
    lines.extend(["", "## NIAH strict JSON gate", ""])
    niah = report.get("niah", {})
    if niah.get("skipped"):
        lines.append("Skipped by --skip-niah.")
    else:
        lines.extend(["| target | hit count | exact key set | gate |", "|---:|---:|---|---|"])
        for target, item in niah.items():
            validation = item["validation"]
            lines.append(f"| {target} | {validation['hit_count']}/3 | {validation['exact_key_set']} | {'PASS' if validation['ok'] else 'FAIL'} |")
    if "arith_gate" in report:
        ag = report["arith_gate"]
        lines.extend(["", "## Arithmetic & Tool-Call Gates", "", f"- Arithmetic 5Q Gate: **{ag['pass_count']}/5 {ag['gate']}**"])
    if "tool_gate" in report:
        tg = report["tool_gate"]
        lines.append(f"- JSON Tool-Call Closure Gate: **{tg['gate']}**")
    lines.extend(["", "## /metrics key lines (hit / pcie / kv / parking)", "", "```text"])
    key_lines = report.get("metrics", {}).get("key_lines", [])
    lines.extend(key_lines if key_lines else ["(no matching lines)"])
    lines.extend(["```", ""])
    if report.get("fatal_error"):
        lines.extend([f"Fatal error: {report['fatal_error']}", ""])
    return "\n".join(lines)



ARITH_QUESTIONS = [
    ("347*89=?", "30883"),
    ("1248/16=?", "78"),
    ("999+2048-513=?", "2534"),
    ("17*23+19=?", "410"),
    ("(125*8)-337=?", "663"),
]

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get current weather for a city",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "City name, e.g. Beijing"},
                "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]},
            },
            "required": ["city"],
        },
    },
}


def run_arith_gate(base_url, model_id):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    out = {"questions": [], "pass_count": 0, "gate": "FAIL"}
    for q, expected in ARITH_QUESTIONS:
        payload = {
            "model": model_id,
            "messages": [{"role": "user", "content": f"只输出一个答案数字，不要任何其他文字、单位或解释。问题：{q} 请直接给出计算结果（整数）。"}],
            "chat_template_kwargs": {"enable_thinking": False},
            "temperature": 0,
            "max_tokens": 32,
            "stream": False,
        }
        req = urllib.request.Request(
            base_url.rstrip("/") + "/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with opener.open(req, timeout=180) as resp:
                obj = json.loads(resp.read().decode("utf-8", errors="replace"))
            content = ((obj.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
            digits = re.sub(r"[^0-9\-]", "", content)
            ok = digits == expected
        except Exception as exc:
            content, digits, ok = f"ERROR {exc}", "", False
        out["questions"].append({"q": q, "expected": expected, "raw": content, "cleaned": digits, "ok": ok})
        if ok:
            out["pass_count"] += 1
    out["gate"] = "PASS" if out["pass_count"] == len(ARITH_QUESTIONS) else "FAIL"
    return out


def run_tool_gate(base_url, model_id):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": "北京现在天气怎么样？请调用工具查询。"}],
        "tools": [TOOL_SPEC],
        "tool_choice": "auto",
        "chat_template_kwargs": {"enable_thinking": False},
        "temperature": 0,
        "max_tokens": 256,
        "stream": False,
    }
    req = urllib.request.Request(
        base_url.rstrip("/") + "/v1/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    out = {"gate": "FAIL", "tool_calls_valid": False, "detail": None}
    try:
        with opener.open(req, timeout=180) as resp:
            obj = json.loads(resp.read().decode("utf-8", errors="replace"))
        msg = ((obj.get("choices") or [{}])[0].get("message") or {})
        tcs = msg.get("tool_calls")
        if isinstance(tcs, list) and tcs:
            fn = tcs[0].get("function") or {}
            args = fn.get("arguments")
            args_obj = json.loads(args) if isinstance(args, str) else args
            ok = fn.get("name") == "get_weather" and isinstance(args_obj, dict) and isinstance(args_obj.get("city"), str)
            out["tool_calls_valid"] = bool(ok)
            out["detail"] = {"name": fn.get("name"), "arguments": args}
    except Exception as exc:
        out["error"] = str(exc)
    out["gate"] = "PASS" if out["tool_calls_valid"] else "FAIL"
    return out

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--model", default="auto")
    parser.add_argument("--profile", default="prod")
    parser.add_argument("--out-dir", default="results")
    parser.add_argument("--skip-niah", action="store_true")
    parser.add_argument("--skip-gates", action="store_true", help="Skip 5Q arithmetic and JSON tool_calls gates")
    args = parser.parse_args()

    bench = Bench(args.base_url, args.model, args.profile, args.out_dir, args.skip_niah)
    report = {
        "profile": args.profile,
        "base_url": args.base_url,
        "model": args.model,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "skip_niah": args.skip_niah,
        "probe": {},
        "fatal_error": None,
    }
    exit_code = 0
    try:
        report["probe"] = bench.probe()
        if not report["probe"]["health"]["ok"] or not report["probe"]["models"]["ok"]:
            raise RuntimeError("健康探活或 /v1/models 失败")
        report["model"] = bench.resolve_model(report["probe"])
        bench.model = report["model"]
        report["decode"] = bench.run_decode()
        report["prefill"] = bench.run_prefill()
        report["niah"] = bench.run_niah()
        if not args.skip_gates:
            report["arith_gate"] = run_arith_gate(args.base_url, report["model"])
            report["tool_gate"] = run_tool_gate(args.base_url, report["model"])
        report["metrics"] = bench.metrics()
        decode_ok = all(
            all(run["ok"] for run in item["runs"])
            for item in report["decode"].values()
        )
        prefill_ok = all(item["response"]["ok"] for item in report["prefill"].values())
        if report["niah"].get("skipped"):
            niah_ok = True
        else:
            niah_ok = all(item["validation"]["ok"] for item in report["niah"].values())
        metrics_ok = report["metrics"]["ok"]
        if not (decode_ok and prefill_ok and niah_ok and metrics_ok):
            exit_code = 1
    except Exception as exc:
        report["fatal_error"] = str(exc)
        exit_code = 2

    bench.out_dir.mkdir(parents=True, exist_ok=True)
    safe_profile = re.sub(r"[^A-Za-z0-9_.-]+", "_", args.profile)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    stem = f"bench_{safe_profile}_{timestamp}"
    json_path = bench.out_dir / f"{stem}.json"
    md_path = bench.out_dir / f"{stem}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(markdown_report(report), encoding="utf-8")
    print(json_path)
    print(md_path)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
