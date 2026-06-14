#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成测试图片，用于验证图片相似度工具"""

from PIL import Image, ImageDraw, ImageFont
import os
import random

def create_test_images():
    """创建测试图片"""
    
    # 创建测试目录
    os.makedirs('test_folder1', exist_ok=True)
    os.makedirs('test_folder2', exist_ok=True)
    
    # 测试用的基础颜色
    colors = [
        (255, 100, 100),   # 红色
        (100, 255, 100),   # 绿色
        (100, 100, 255),   # 蓝色
        (255, 200, 100),   # 橙色
        (200, 100, 255),   # 紫色
    ]
    
    # 文件夹1 - 创建几张不同分辨率的图片
    for i in range(5):
        # 不同尺寸
        sizes = [(200, 200), (400, 300), (300, 400), (500, 500), (250, 350)]
        w, h = sizes[i]
        img = Image.new('RGB', (w, h), colors[i])
        draw = ImageDraw.Draw(img)
        
        # 添加一些形状
        draw.rectangle([w*0.2, h*0.2, w*0.8, h*0.8], fill=(255, 255, 255))
        draw.ellipse([w*0.3, h*0.3, w*0.7, h*0.7], fill=colors[i])
        
        # 添加文字
        draw.text((w*0.1, h*0.1), f"Image {i+1}", fill=(0, 0, 0))
        
        img.save(f'test_folder1/image_{i+1}.png')
        print(f'创建: test_folder1/image_{i+1}.png ({w}x{h})')
    
    # 文件夹2 - 创建相似的图片（轻微修改）和不同的图片
    for i in range(5):
        if i < 3:
            # 前3张是文件夹1中前3张的相似版本（不同尺寸、轻微变化）
            sizes = [(180, 220), (380, 280), (320, 420)]
            w, h = sizes[i]
            img = Image.new('RGB', (w, h), colors[i])
            draw = ImageDraw.Draw(img)
            
            # 相似但有轻微差异的形状
            draw.rectangle([w*0.18, h*0.22, w*0.82, h*0.78], fill=(250, 250, 250))
            draw.ellipse([w*0.28, h*0.32, w*0.72, h*0.68], fill=colors[i])
            
            draw.text((w*0.1, h*0.1), f"Similar {i+1}", fill=(0, 0, 0))
            
            img.save(f'test_folder2/similar_{i+1}.png')
            print(f'创建: test_folder2/similar_{i+1}.png ({w}x{h}) - 相似版本')
        else:
            # 后2张是完全不同的图片
            w, h = 300 + i*50, 300 + i*30
            img = Image.new('RGB', (w, h), (50 + i*40, 50 + i*30, 50 + i*20))
            draw = ImageDraw.Draw(img)
            
            # 完全不同的图案
            for _ in range(20):
                x1 = random.randint(0, w)
                y1 = random.randint(0, h)
                x2 = random.randint(0, w)
                y2 = random.randint(0, h)
                draw.line([x1, y1, x2, y2], fill=(255, 255, 255), width=2)
            
            draw.text((w*0.1, h*0.1), f"Different {i-2}", fill=(255, 255, 255))
            
            img.save(f'test_folder2/different_{i-2}.png')
            print(f'创建: test_folder2/different_{i-2}.png ({w}x{h}) - 完全不同')
    
    # 额外创建一张几乎一模一样的图片（用于测试高相似度匹配）
    img1 = Image.open('test_folder1/image_1.png')
    img_copy = img1.copy()
    # 轻微调整亮度
    pixels = img_copy.load()
    w, h = img_copy.size
    for x in range(w):
        for y in range(h):
            r, g, b = pixels[x, y]
            pixels[x, y] = (min(255, r+5), min(255, g+5), min(255, b+5))
    img_copy.save('test_folder2/almost_same.png')
    print(f'创建: test_folder2/almost_same.png - 几乎相同的副本')
    
    print('\n测试图片创建完成！')
    print(f'  test_folder1: 5 张图片')
    print(f'  test_folder2: 6 张图片 (3张相似 + 2张不同 + 1张几乎相同)')

if __name__ == '__main__':
    create_test_images()
