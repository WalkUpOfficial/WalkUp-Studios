import ollama, base64

r = ollama.generate(
    model="qwen3:8b",
    prompt="生成一张 8x8 的纯红色 PNG 图片，只输出 base64，不要任何解释",
)
s = r.response.strip().strip("`")
try:
    raw = base64.b64decode(s, validate=True)
    print("解出字节数：", len(raw), "开头：", raw[:8])
except Exception as e:
    print("解码失败：", e)
