# Samples

本目录是验证产物占位。

## 实际样本

完整的 9 个 v4 验证 mp4(每个 ~5-10 MB)+ 9 张参考图,
发布在原仓库的 `samples/v4-validation/` 下(已在 `.gitignore` 中排除,避免大文件入库)。

## 复现验证

```bash
# 跑通 4 模板 × 5 色系,产出 9 个验证 mp4
python ../src/vertical/text_to_video.py \
    --text "测试文案,30s 内" \
    --output v4_t1_sphere.mp4 \
    --template sphere_formula

python ../src/vertical/text_to_video.py \
    --text "测试文案,30s 内" \
    --output v4_t2_coin.mp4 \
    --template coin_set

# ... 9 个组合
```

## 三段比例验证(26 视频行扫描)

详见 [`../docs/02-vertical-template.md`](../docs/02-vertical-template.md) §"真实三段比例"。

工具脚本:`triple-zone-template-detection`(原项目内,本仓库未抽离)。
