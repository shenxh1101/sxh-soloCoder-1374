#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""创建更复杂的测试数据，用于测试新功能"""

from PIL import Image, ImageDraw
import os
import random

def create_complex_test_data():
    """创建有子目录、同名文件、小图的复杂测试结构"""
    
    os.makedirs('test_complex/a/photos', exist_ok=True)
    os.makedirs('test_complex/a/thumbnails', exist_ok=True)
    os.makedirs('test_complex/a/backup', exist_ok=True)
    os.makedirs('test_complex/b/photos', exist_ok=True)
    os.makedirs('test_complex/b/thumbnails', exist_ok=True)
    os.makedirs('test_complex/cache', exist_ok=True)
    
    colors = [
        (255, 100, 100), (100, 255, 100), (100, 100, 255),
        (255, 200, 100), (200, 100, 255), (100, 200, 255)
    ]
    
    # 创建正常尺寸的图片
    for i in range(4):
        w, h = 400, 300
        color = colors[i]
        
        # A文件夹photos目录
        img = Image.new('RGB', (w, h), color)
        draw = ImageDraw.Draw(img)
        draw.rectangle([50, 50, 350, 250], fill=(255, 255, 255))
        draw.ellipse([100, 100, 300, 200], fill=color)
        draw.text((20, 20), f"Img {i+1}", fill=(0, 0, 0))
        img.save(f'test_complex/a/photos/photo_{i+1}.png')
        
        # A文件夹backup目录（同名文件！用于测试重命名）
        img.save(f'test_complex/a/backup/photo_{i+1}.png')
        
        # B文件夹photos目录 - 相似版本
        img2 = Image.new('RGB', (w + 10, h - 5), color)
        draw2 = ImageDraw.Draw(img2)
        draw2.rectangle([45, 55, 355, 245], fill=(250, 250, 250))
        draw2.ellipse([95, 105, 305, 205], fill=color)
        draw2.text((20, 20), f"Copy {i+1}", fill=(0, 0, 0))
        img2.save(f'test_complex/b/photos/photo_{i+1}.png')
        
        # B文件夹photos目录 - 另一个相似版本（制造Top-N场景）
        img3 = Image.new('RGB', (w - 20, h + 10), color)
        draw3 = ImageDraw.Draw(img3)
        draw3.rectangle([60, 40, 340, 260], fill=(255, 255, 255))
        draw3.ellipse([105, 95, 295, 205], fill=color)
        draw3.text((20, 20), f"Alt {i+1}", fill=(0, 0, 0))
        img3.save(f'test_complex/b/photos/photo_{i+1}_alt.png')
    
    # 创建缩略图（小尺寸，用于测试--min-size过滤）
    for i in range(3):
        img = Image.new('RGB', (100, 75), colors[i])
        draw = ImageDraw.Draw(img)
        draw.text((5, 5), f"Thumb {i+1}", fill=(0, 0, 0))
        img.save(f'test_complex/a/thumbnails/thumb_{i+1}.png')
        img.save(f'test_complex/b/thumbnails/thumb_{i+1}.png')
    
    # 创建不同格式的文件
    img = Image.new('RGB', (400, 300), (200, 200, 100))
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 50, 350, 250], fill=(255, 255, 255))
    img.save('test_complex/a/photos/test.jpg')
    img.save('test_complex/b/photos/test.jpg')
    
    img2 = Image.new('RGB', (300, 300), (150, 200, 150))
    img2.save('test_complex/a/photos/test.bmp')
    img2.save('test_complex/b/photos/test.bmp')
    
    # 创建排除目录中的图片（用于测试--exclude）
    img = Image.new('RGB', (400, 300), (255, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.text((20, 20), "EXCLUDE ME", fill=(255, 255, 255))
    img.save('test_complex/cache/excluded_1.png')
    img.save('test_complex/a/thumbnails/excluded_2.png')  # 也放一个在thumbnails
    
    print("复杂测试数据创建完成！")
    print("""
目录结构:
test_complex/
├── a/
│   ├── photos/          # 4张png + 1张jpg + 1张bmp
│   ├── thumbnails/      # 3张小图 + 1张需排除
│   └── backup/          # 4张与photos同名的文件
├── b/
│   ├── photos/          # 4张相似png + 4张变体 + 1张jpg + 1张bmp
│   └── thumbnails/      # 3张小图
└── cache/               # 需排除的目录
    """)

if __name__ == '__main__':
    create_complex_test_data()
