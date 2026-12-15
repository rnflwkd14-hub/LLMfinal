"""FLUX.2 klein 4B를 남은 VRAM 3GB 안팎에서 돌리는 생성기 (서버, 11/28: 학습과 GPU를 나눠 쓸 때).
gen_base_assets.py candidates 와 같은 명세·같은 출력(<BASE>/assets/<out_dir>/<id>/s<seed>.png)·같은 seed 생성기.

  1) 글 인코더(Qwen3 4B)를 CPU bf16 으로 올려 프롬프트를 모두 미리 인코딩하고 내린다
  2) transformer 만 nf4 로 GPU 에 올려 4단계 생성 (output_type=latent)
  3) VAE 는 GPU 에서 작게 들고 있다가 풀기(decode)만 CPU float32 로

    GYODAN_VRAM_CAP_GB=3 python gen_lowvram.py SPEC.json

명세 칸 (선택): job["full_prompt"] 가 있으면 style·role_style 을 붙이지 않고 그대로 쓴다.
                job["ref"] (이미지 경로) 가 있으면 그 그림을 참조로 넣어 편집 생성한다 (같은 얼굴 맞추기, 11/29 K04 밤 초상).
"""
from __future__ import annotations

import getpass, json, os, sys, time
from pathlib import Path

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
import torch  # noqa: E402

BASE = Path(os.environ.get("GYODAN_BASE", f"/data/{getpass.getuser()}/projects/LLM"))
REPO = "black-forest-labs/FLUX.2-klein-4B"
CAP = float(os.environ.get("GYODAN_VRAM_CAP_GB", "3"))


def main() -> None:
    from diffusers import BitsAndBytesConfig, Flux2KleinPipeline, Flux2Transformer2DModel
    from PIL import Image

    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = BASE / "assets" / spec.get("out_dir", "edel"); out.mkdir(parents=True, exist_ok=True)
    jobs = [(j, j.get("full_prompt") or f"{spec['style']}, {spec.get('role_style', {}).get(j.get('style_key', j['role']), '')}, {j['prompt']}") for j in spec["candidates"]]

    t0 = time.time()
    enc = Flux2KleinPipeline.from_pretrained(REPO, transformer=None, vae=None, torch_dtype=torch.bfloat16)
    embeds = {}
    with torch.no_grad():
        for j, p in jobs:
            embeds[j["id"]] = enc.encode_prompt(prompt=p, device=torch.device("cpu"))[0]
    del enc
    print("ENCODED", len(embeds), round(time.time() - t0, 1), flush=True)

    total = torch.cuda.get_device_properties(0).total_memory / 2**30
    torch.cuda.set_per_process_memory_fraction(min(1.0, CAP / total))
    bnb = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16)
    tr = Flux2Transformer2DModel.from_pretrained(REPO, subfolder="transformer", quantization_config=bnb, torch_dtype=torch.bfloat16)
    pipe = Flux2KleinPipeline.from_pretrained(REPO, transformer=tr, text_encoder=None, tokenizer=None, torch_dtype=torch.bfloat16)
    pipe.transformer.to("cuda"); pipe.vae.to("cuda")
    for j, _ in jobs:
        d = out / j["id"]; d.mkdir(exist_ok=True)
        for seed in j.get("seeds", spec["seeds"]):  # job["seeds"] 가 있으면 그것 (11/29 다시 그리기)
            t = time.time()
            with torch.no_grad():
                kw = {}
                if j.get("ref"):
                    r = Image.open(os.path.expandvars(j["ref"])).convert("RGBA"); bg = Image.new("RGBA", r.size, (120, 112, 124, 255))  # 투명 초상은 단색 배경에 얹는다
                    kw["image"] = [Image.alpha_composite(bg, r).convert("RGB").resize(tuple(j["size"]), Image.NEAREST)]
                lat = pipe(prompt_embeds=embeds[j["id"]].to("cuda"), width=j["size"][0], height=j["size"][1], num_inference_steps=4,
                           generator=torch.Generator("cuda").manual_seed(seed), output_type="latent", **kw).images
                pipe.vae.to("cpu", torch.float32)
                img = pipe.vae.decode(lat.to("cpu", torch.float32), return_dict=False)[0]
                img = pipe.image_processor.postprocess(img, output_type="pil")[0]
                pipe.vae.to("cuda", torch.bfloat16)
            img.save(d / f"s{seed}.png")
            print(j["id"], seed, round(time.time() - t, 1), round(torch.cuda.max_memory_allocated() / 2**30, 2), flush=True)
    print("DONE")


if __name__ == "__main__":
    main()
