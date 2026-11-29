# Methodology & Architectural Comparison

## Reference Research
Based on `WestChaeVI/Flood_Hazard_Level_Classification` (*"Enhancing the Safety Response Capability of Flood Hazard Level Classification Model using DINOv2 Unsupervised Image Learning and Parameter Tuning"*).

## Exact Research vs. This Implementation
- **DINOv2 Backbone:** Uses `facebook/dinov2-small` (`ViT-S/14`) instead of larger `ViT-L/14` or `ViT-g/14` to fit within the 4 GB VRAM budget of the NVIDIA GTX 1650.
- **Mask2Former Compatibility:** Hugging Face `Mask2FormerForUniversalSegmentation` expects hierarchical multi-scale features, whereas DINOv2 is a plain single-scale ViT. We bridge DINOv2's intermediate patch tokens via `DINOv2MultiScaleFPN` for trainable fine-tuning, and provide `facebook/mask2former-swin-tiny-ade-semantic` for out-of-the-box `water`/`river` masks.
- **Dual Ratio Modes:** Both `reference_normalized` (`water_px / calibrated_max_water_px`) and `roi_based` (`water_px / valid_roi_px`) are implemented separately and labeled in every API response.
