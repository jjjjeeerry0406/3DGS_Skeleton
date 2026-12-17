"""2026-12-17: GVM (Generative Video Matting) alpha for still photos: each photo as a static 8-frame clip (demo.py image path is unfinished).
usage: run_gvm.py <img_dir> <out_dir> [names...]   (no names = all)"""
import sys, os, numpy as np, torch, torch.nn.functional as F
sys.path.insert(0, os.path.expanduser("~/GVM")); os.chdir(os.path.expanduser("~/GVM"))
from PIL import Image
from diffusers import AutoencoderKLTemporalDecoder, FlowMatchEulerDiscreteScheduler
from gvm.pipelines.pipeline_gvm import GVMPipeline
from gvm.models.unet_spatio_temporal_condition import UNetSpatioTemporalConditionModel
from torchvision.transforms import ToTensor, Resize
src, dst = sys.argv[1], sys.argv[2]; names = sys.argv[3:] or sorted(os.listdir(src)); os.makedirs(dst, exist_ok=True)
W = "data/weights"
vae = AutoencoderKLTemporalDecoder.from_pretrained(W, subfolder="vae", torch_dtype=torch.float16)
sch = FlowMatchEulerDiscreteScheduler.from_pretrained(W, subfolder="scheduler")
unet = UNetSpatioTemporalConditionModel.from_pretrained(W + "/unet", subfolder="unet", class_embed_type=None, torch_dtype=torch.float16)
pipe = GVMPipeline(vae=vae, unet=unet, scheduler=sch)
from peft import LoraConfig, LoraModel, set_peft_model_state_dict
cfg = LoraConfig.from_pretrained(W + "/unet"); ck = torch.load(W + "/unet/pytorch_lora_weights.pt", map_location="cpu")
pipe.unet = LoraModel(pipe.unet, cfg, "default"); r = set_peft_model_state_dict(pipe.unet, ck); print("lora unexpected", len(getattr(r, "unexpected_keys", []) or []))
pipe = pipe.to("cuda", torch.float16)
import time
NF = 4
for n in names:
    t0 = time.time(); im = Image.open(os.path.join(src, n)).convert("RGB"); H0, W0 = im.size[1], im.size[0]
    x = Resize(size=int(os.environ.get("GVM_SIZE", 720)), max_size=int(os.environ.get("GVM_MAX", 1024)))(ToTensor()(im))
    b = x.unsqueeze(0).repeat(NF, 1, 1, 1)
    ph, pw = int(np.ceil(b.shape[2] / 32) * 32), int(np.ceil(b.shape[3] / 32) * 32)
    t, l = (ph - b.shape[2]) // 2, (pw - b.shape[3]) // 2
    P = torch.zeros(NF, 3, ph, pw); P[:, :, t:t + b.shape[2], l:l + b.shape[3]] = b
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16):
        out = pipe(P.to("cuda"), num_frames=NF, num_overlap_frames=1, num_interp_frames=1, decode_chunk_size=4,
                   num_inference_steps=1, mode="matte", use_clip_img_emb=False, noise_type="zeros")
    a = out.alpha[:, :, t:t + b.shape[2], l:l + b.shape[3]]
    a = a.float().mean(0, keepdim=True)[:, :1] if a.shape[1] in (1, 3) else a.float().mean(0, keepdim=True)
    a = F.interpolate(a, (H0, W0), mode="bilinear")[0, 0].clamp(0, 1).cpu().numpy()
    Image.fromarray((a * 255).astype(np.uint8)).save(os.path.join(dst, os.path.splitext(n)[0] + ".png")); print(n, "%.1fs" % (time.time() - t0), "maxmem %.1f GB" % (torch.cuda.max_memory_allocated() / 1e9), flush=True)
