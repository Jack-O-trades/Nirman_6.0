# Model Training Guide (GTX 1650 CUDA)

1. Prepare `datasets/processed/manifest.json` with `image_path`, `mask_path`, `camera_id`, and `video_id`.
2. Ensure CUDA PyTorch is active (`python utils\gpu_diagnostics.py`). Training enforces CUDA and will raise a `RuntimeError` if `torch.cuda.is_available()` is `False`.
3. Run transfer learning with frozen DINOv2 backbone, FP16 AMP, and gradient accumulation:
```powershell
python training\train.py --manifest datasets\processed\manifest.json --epochs 20 --batch-size 2
```
4. TensorBoard logs and checkpoints (`best_model.pt`, `last_model.pt`) are saved to `checkpoints/`.
