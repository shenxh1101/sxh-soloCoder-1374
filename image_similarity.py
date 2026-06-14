#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图片相似度比较工具
支持 aHash、dHash、pHash 三种感知哈希算法
可生成HTML对比报告，支持移动/复制匹配图片
"""

import os
import sys
import argparse
import shutil
import html
import json
import csv
from pathlib import Path
from collections import defaultdict
from PIL import Image

DEFAULT_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.tif'}


def _get_pixels(img):
    """获取图片像素数据的辅助函数"""
    w, h = img.size
    pixels = img.load()
    result = []
    for y in range(h):
        for x in range(w):
            result.append(pixels[x, y])
    return result


def average_hash(image, hash_size=8):
    """
    均值哈希算法 (aHash)
    将图片缩放到 hash_size x hash_size，转为灰度，计算均值，
    大于均值的像素记为1，否则为0，生成哈希值
    """
    resized = image.resize((hash_size, hash_size), Image.LANCZOS).convert('L')
    pixels = _get_pixels(resized)
    avg = sum(pixels) / len(pixels)
    bits = [1 if p > avg else 0 for p in pixels]
    return bits


def difference_hash(image, hash_size=8):
    """
    差值哈希算法 (dHash)
    将图片缩放到 (hash_size+1) x hash_size，转为灰度，
    比较每行相邻像素，左>右记为1，否则为0
    """
    resized = image.resize((hash_size + 1, hash_size), Image.LANCZOS).convert('L')
    w, h = resized.size
    pixels = resized.load()
    bits = []
    for row in range(h):
        for col in range(w - 1):
            left = pixels[col, row]
            right = pixels[col + 1, row]
            bits.append(1 if left > right else 0)
    return bits


def perceptual_hash(image, hash_size=8, highfreq_factor=4):
    """
    感知哈希算法 (pHash)
    使用离散余弦变换(DCT)，提取低频分量
    """
    import math
    
    size = hash_size * highfreq_factor
    resized = image.resize((size, size), Image.LANCZOS).convert('L')
    pixels = _get_pixels(resized)
    
    def dct_2d(matrix, size):
        result = [[0.0] * size for _ in range(size)]
        for u in range(size):
            for v in range(size):
                sum_val = 0.0
                for x in range(size):
                    for y in range(size):
                        sum_val += matrix[x][y] * math.cos((2 * x + 1) * u * math.pi / (2 * size)) * math.cos((2 * y + 1) * v * math.pi / (2 * size))
                cu = 1.0 / math.sqrt(2) if u == 0 else 1.0
                cv = 1.0 / math.sqrt(2) if v == 0 else 1.0
                result[u][v] = 0.25 * cu * cv * sum_val
        return result
    
    matrix = []
    for i in range(size):
        row = pixels[i * size:(i + 1) * size]
        matrix.append([float(p) for p in row])
    
    dct_result = dct_2d(matrix, size)
    
    dct_low = []
    for i in range(hash_size):
        for j in range(hash_size):
            dct_low.append(dct_result[i][j])
    
    avg = sum(dct_low[1:]) / (len(dct_low) - 1)
    bits = [1 if p > avg else 0 for p in dct_low]
    return bits


def hamming_distance(bits1, bits2):
    """计算汉明距离"""
    return sum(b1 != b2 for b1, b2 in zip(bits1, bits2))


def similarity_percentage(bits1, bits2):
    """计算相似度百分比"""
    if len(bits1) != len(bits2):
        raise ValueError("Hash lengths do not match")
    distance = hamming_distance(bits1, bits2)
    total = len(bits1)
    return (1 - distance / total) * 100


def _parse_size(size_str):
    """解析尺寸字符串，如 '800x600' 返回 (800, 600)"""
    if not size_str:
        return None
    try:
        w, h = size_str.lower().split('x')
        return (int(w.strip()), int(h.strip()))
    except Exception:
        return None


def get_image_files(folder, exclude_dirs=None, allowed_extensions=None, min_size=None, base_folder=None):
    """
    获取文件夹中所有图片文件
    
    Args:
        folder: 要扫描的文件夹
        exclude_dirs: 要排除的子目录名称列表
        allowed_extensions: 允许的扩展名集合（带点，如 {'.jpg', '.png'}）
        min_size: 最小尺寸 (width, height)，小于此尺寸的图片将被跳过
        base_folder: 基础文件夹，用于计算相对路径
    """
    image_files = []
    folder_path = Path(folder)
    if not folder_path.exists():
        print(f"警告: 文件夹不存在: {folder}", file=sys.stderr)
        return image_files
    
    if base_folder is None:
        base_folder = folder_path
    base_path = Path(base_folder)
    
    if exclude_dirs is None:
        exclude_dirs = set()
    else:
        exclude_dirs = set(d.lower() for d in exclude_dirs)
    
    if allowed_extensions is None:
        allowed_extensions = DEFAULT_EXTENSIONS
    else:
        allowed_extensions = set(ext.lower() for ext in allowed_extensions)
    
    skipped_min_size = 0
    
    for root, dirs, files in os.walk(folder_path):
        dirs[:] = [d for d in dirs if d.lower() not in exclude_dirs]
        
        for file in files:
            ext = Path(file).suffix.lower()
            if ext not in allowed_extensions:
                continue
            
            full_path = Path(root) / file
            
            if min_size:
                try:
                    with Image.open(full_path) as img:
                        w, h = img.size
                        if w < min_size[0] or h < min_size[1]:
                            skipped_min_size += 1
                            continue
                except Exception as e:
                    print(f"警告: 无法读取图片尺寸 {full_path}: {e}", file=sys.stderr)
                    continue
            
            image_files.append(full_path)
    
    if skipped_min_size > 0:
        print(f"  因尺寸过小跳过 {skipped_min_size} 张图片", file=sys.stderr)
    
    return sorted(image_files)


def compute_hashes(image_files, algorithm='phash', hash_size=8, quiet=False):
    """批量计算图片哈希值"""
    hashes = {}
    hash_funcs = {
        'ahash': average_hash,
        'dhash': difference_hash,
        'phash': perceptual_hash,
    }
    
    if algorithm not in hash_funcs:
        raise ValueError(f"不支持的哈希算法: {algorithm}")
    
    hash_func = hash_funcs[algorithm]
    total = len(image_files)
    
    for idx, img_path in enumerate(image_files, 1):
        try:
            with Image.open(img_path) as img:
                img = img.copy()
                hash_bits = hash_func(img, hash_size=hash_size)
                hashes[str(img_path)] = hash_bits
        except Exception as e:
            print(f"警告: 无法处理图片 {img_path}: {e}", file=sys.stderr)
    
    return hashes


def find_similar_pairs(hashes1, hashes2, threshold=90.0):
    """
    找出两个哈希集合中相似度超过阈值的图片对
    返回按相似度降序排列的列表
    """
    pairs = []
    
    for path1, hash1 in hashes1.items():
        for path2, hash2 in hashes2.items():
            sim = similarity_percentage(hash1, hash2)
            if sim >= threshold:
                pairs.append({
                    'file1': path1,
                    'file2': path2,
                    'similarity': round(sim, 2)
                })
    
    pairs.sort(key=lambda x: x['similarity'], reverse=True)
    return pairs


def filter_pairs_top_n(pairs, top_n=1, direction='both'):
    """
    按每张图片保留 Top-N 匹配结果
    
    Args:
        pairs: 原始匹配对列表
        top_n: 每张图片保留的匹配数量
        direction: 'file1' - 按file1分组取TopN; 'file2' - 按file2分组; 'both' - 双向
    """
    if top_n <= 0:
        return pairs
    
    if direction == 'file1':
        groups = defaultdict(list)
        for p in pairs:
            groups[p['file1']].append(p)
        
        result = []
        for file1, matches in groups.items():
            matches.sort(key=lambda x: x['similarity'], reverse=True)
            result.extend(matches[:top_n])
        result.sort(key=lambda x: x['similarity'], reverse=True)
        return result
    
    elif direction == 'file2':
        groups = defaultdict(list)
        for p in pairs:
            groups[p['file2']].append(p)
        
        result = []
        for file2, matches in groups.items():
            matches.sort(key=lambda x: x['similarity'], reverse=True)
            result.extend(matches[:top_n])
        result.sort(key=lambda x: x['similarity'], reverse=True)
        return result
    
    else:
        groups1 = defaultdict(list)
        groups2 = defaultdict(list)
        for p in pairs:
            groups1[p['file1']].append(p)
            groups2[p['file2']].append(p)
        
        top_for_1 = set()
        for file1, matches in groups1.items():
            matches.sort(key=lambda x: x['similarity'], reverse=True)
            for p in matches[:top_n]:
                top_for_1.add((p['file1'], p['file2']))
        
        top_for_2 = set()
        for file2, matches in groups2.items():
            matches.sort(key=lambda x: x['similarity'], reverse=True)
            for p in matches[:top_n]:
                top_for_2.add((p['file1'], p['file2']))
        
        selected = top_for_1 | top_for_2
        result = [p for p in pairs if (p['file1'], p['file2']) in selected]
        result.sort(key=lambda x: x['similarity'], reverse=True)
        return result


def filter_pairs_best_only(pairs, direction='both'):
    """每张图只保留最匹配的一个，等同于 top_n=1"""
    return filter_pairs_top_n(pairs, top_n=1, direction=direction)


def _get_unique_destination(dest_dir, filename, preserve_structure=False, rel_path=None):
    """
    获取唯一的目标路径，避免文件覆盖
    
    Args:
        dest_dir: 目标根目录
        filename: 原始文件名
        preserve_structure: 是否保留目录结构
        rel_path: 相对于源文件夹的路径（用于保留结构）
    
    Returns:
        (target_path, used_filename) - 目标路径和最终使用的文件名
    """
    dest_path = Path(dest_dir)
    
    if preserve_structure and rel_path:
        target_path = dest_path / rel_path
        target_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        target_path = dest_path / filename
    
    if not target_path.exists():
        return target_path, target_path.name
    
    stem = target_path.stem
    suffix = target_path.suffix
    parent = target_path.parent
    counter = 1
    
    while True:
        new_name = f"{stem}_{counter}{suffix}"
        new_path = parent / new_name
        if not new_path.exists():
            return new_path, new_name
        counter += 1


def _get_relative_path(file_path, base_folder):
    """获取相对于基础文件夹的路径"""
    try:
        return Path(file_path).resolve().relative_to(Path(base_folder).resolve())
    except ValueError:
        return Path(file_path).name


def copy_matches(pairs, output_dir, folder1, folder2,
                folder1_name='folder1', folder2_name='folder2',
                preserve_structure=False, auto_rename=True):
    """
    将匹配的图片复制到输出文件夹
    
    Args:
        pairs: 匹配对列表
        output_dir: 输出根目录
        folder1: 源文件夹1路径（用于计算相对路径）
        folder2: 源文件夹2路径
        folder1_name: 输出目录中文件夹1的子目录名
        folder2_name: 输出目录中文件夹2的子目录名
        preserve_structure: 是否保留原目录结构
        auto_rename: 是否自动重命名以避免覆盖
    
    Returns:
        path_map: {old_path: new_path} 路径映射表
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    dir1 = output_path / folder1_name
    dir2 = output_path / folder2_name
    dir1.mkdir(exist_ok=True)
    dir2.mkdir(exist_ok=True)
    
    copied = set()
    path_map = {}
    
    for pair in pairs:
        src1 = Path(pair['file1'])
        src2 = Path(pair['file2'])
        
        if str(src1) not in copied:
            rel_path1 = _get_relative_path(src1, folder1) if preserve_structure else None
            if auto_rename:
                dst1, used_name = _get_unique_destination(dir1, src1.name, preserve_structure, rel_path1)
            else:
                dst1 = dir1 / (rel_path1 if preserve_structure else src1.name)
                dst1.parent.mkdir(parents=True, exist_ok=True)
            
            shutil.copy2(src1, dst1)
            path_map[str(src1)] = str(dst1)
            copied.add(str(src1))
        else:
            if str(src1) in path_map:
                pass
        
        if str(src2) not in copied:
            rel_path2 = _get_relative_path(src2, folder2) if preserve_structure else None
            if auto_rename:
                dst2, used_name = _get_unique_destination(dir2, src2.name, preserve_structure, rel_path2)
            else:
                dst2 = dir2 / (rel_path2 if preserve_structure else src2.name)
                dst2.parent.mkdir(parents=True, exist_ok=True)
            
            shutil.copy2(src2, dst2)
            path_map[str(src2)] = str(dst2)
            copied.add(str(src2))
    
    print(f"已复制 {len(copied)} 张图片到 {output_dir}")
    return path_map


def move_matches(pairs, output_dir, folder1, folder2,
                folder1_name='folder1', folder2_name='folder2',
                preserve_structure=False, auto_rename=True):
    """
    将匹配的图片移动到输出文件夹
    
    Args:
        pairs: 匹配对列表
        output_dir: 输出根目录
        folder1: 源文件夹1路径
        folder2: 源文件夹2路径
        folder1_name: 输出目录中文件夹1的子目录名
        folder2_name: 输出目录中文件夹2的子目录名
        preserve_structure: 是否保留原目录结构
        auto_rename: 是否自动重命名以避免覆盖
    
    Returns:
        path_map: {old_path: new_path} 路径映射表
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    dir1 = output_path / folder1_name
    dir2 = output_path / folder2_name
    dir1.mkdir(exist_ok=True)
    dir2.mkdir(exist_ok=True)
    
    moved = set()
    path_map = {}
    
    for pair in pairs:
        src1 = Path(pair['file1'])
        src2 = Path(pair['file2'])
        
        if str(src1) not in moved and src1.exists():
            rel_path1 = _get_relative_path(src1, folder1) if preserve_structure else None
            if auto_rename:
                dst1, used_name = _get_unique_destination(dir1, src1.name, preserve_structure, rel_path1)
            else:
                dst1 = dir1 / (rel_path1 if preserve_structure else src1.name)
                dst1.parent.mkdir(parents=True, exist_ok=True)
            
            shutil.move(str(src1), str(dst1))
            path_map[str(src1)] = str(dst1)
            moved.add(str(src1))
        
        if str(src2) not in moved and src2.exists():
            rel_path2 = _get_relative_path(src2, folder2) if preserve_structure else None
            if auto_rename:
                dst2, used_name = _get_unique_destination(dir2, src2.name, preserve_structure, rel_path2)
            else:
                dst2 = dir2 / (rel_path2 if preserve_structure else src2.name)
                dst2.parent.mkdir(parents=True, exist_ok=True)
            
            shutil.move(str(src2), str(dst2))
            path_map[str(src2)] = str(dst2)
            moved.add(str(src2))
    
    print(f"已移动 {len(moved)} 张图片到 {output_dir}")
    return path_map


def export_csv(pairs, output_file, algorithm=None, threshold=None, hash_size=None):
    """导出匹配结果为CSV文件"""
    with open(output_file, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(['file1', 'file2', 'similarity', 'algorithm', 'threshold', 'hash_size'])
        
        for pair in pairs:
            writer.writerow([
                pair['file1'],
                pair['file2'],
                pair['similarity'],
                algorithm or '',
                threshold or '',
                hash_size or ''
            ])
    
    print(f"CSV报告已生成: {output_file}")


def export_json(pairs, output_file, algorithm=None, threshold=None, hash_size=None, folder1=None, folder2=None):
    """导出匹配结果为JSON文件"""
    data = {
        'metadata': {
            'algorithm': algorithm,
            'threshold': threshold,
            'hash_size': hash_size,
            'folder1': folder1,
            'folder2': folder2,
            'total_matches': len(pairs)
        },
        'matches': pairs
    }
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"JSON报告已生成: {output_file}")


def generate_html_report(pairs, output_file, folder1_label='文件夹1', folder2_label='文件夹2',
                        path_map=None, metadata=None):
    """
    生成HTML对比报告
    
    Args:
        pairs: 匹配对列表
        output_file: 输出文件路径
        folder1_label: 文件夹1显示名称
        folder2_label: 文件夹2显示名称
        path_map: 路径映射表 {old_path: new_path}，文件被移动后用于更新报告中的路径
        metadata: 元数据字典，显示在报告头部
    """
    if path_map is None:
        path_map = {}
    
    def get_display_path(old_path):
        """获取用于显示的路径"""
        return path_map.get(old_path, old_path)
    
    def get_image_uri(file_path):
        """获取图片的 file URI"""
        actual_path = path_map.get(file_path, file_path)
        abs_path = os.path.abspath(actual_path)
        return 'file:///' + abs_path.replace('\\', '/')
    
    metadata_html = ''
    if metadata:
        meta_parts = []
        if 'algorithm' in metadata:
            meta_parts.append(f"算法: {metadata['algorithm'].upper()}")
        if 'threshold' in metadata:
            meta_parts.append(f"阈值: {metadata['threshold']}%")
        if 'hash_size' in metadata:
            meta_parts.append(f"哈希尺寸: {metadata['hash_size']}")
        if meta_parts:
            metadata_html = f"<div style=\"margin-top: 8px; color: #888; font-size: 13px;\">{' | '.join(meta_parts)}</div>"
    
    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>图片相似度对比报告</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: #f5f5f5;
            padding: 20px;
        }}
        .header {{
            background: white;
            padding: 24px;
            border-radius: 8px;
            margin-bottom: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}
        .header h1 {{
            font-size: 24px;
            color: #333;
            margin-bottom: 8px;
        }}
        .header .stats {{
            color: #666;
            font-size: 14px;
        }}
        .header .stats strong {{
            color: #2196F3;
            font-size: 18px;
        }}
        .filter-info {{
            background: #e3f2fd;
            border-left: 4px solid #2196F3;
            padding: 12px 16px;
            margin-bottom: 20px;
            border-radius: 4px;
            color: #1565C0;
            font-size: 13px;
        }}
        .pair {{
            background: white;
            border-radius: 8px;
            margin-bottom: 16px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        .pair-header {{
            padding: 12px 16px;
            background: #fafafa;
            border-bottom: 1px solid #eee;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .pair-index {{
            font-weight: 600;
            color: #333;
        }}
        .similarity {{
            font-weight: 700;
            font-size: 18px;
        }}
        .similarity.high {{ color: #4CAF50; }}
        .similarity.medium {{ color: #FF9800; }}
        .similarity.low {{ color: #f44336; }}
        .images {{
            display: flex;
            gap: 16px;
            padding: 16px;
        }}
        .image-container {{
            flex: 1;
            display: flex;
            flex-direction: column;
        }}
        .image-container .label {{
            font-size: 12px;
            color: #888;
            margin-bottom: 8px;
            font-weight: 500;
        }}
        .image-container img {{
            width: 100%;
            height: auto;
            max-height: 300px;
            object-fit: contain;
            background: #f0f0f0;
            border-radius: 4px;
        }}
        .image-container .path {{
            font-size: 11px;
            color: #999;
            margin-top: 8px;
            word-break: break-all;
            font-family: monospace;
        }}
        .image-container .path.moved {{
            color: #FF9800;
        }}
        .no-results {{
            text-align: center;
            padding: 60px 20px;
            color: #999;
            font-size: 16px;
        }}
        details {{
            margin-bottom: 16px;
        }}
        details > summary {{
            background: white;
            padding: 12px 16px;
            border-radius: 8px;
            cursor: pointer;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            list-style: none;
            font-weight: 500;
            color: #333;
        }}
        details > summary::-webkit-details-marker {{
            display: none;
        }}
        details > summary::before {{
            content: '▶';
            display: inline-block;
            margin-right: 8px;
            transition: transform 0.2s;
            font-size: 10px;
            color: #999;
        }}
        details[open] > summary::before {{
            transform: rotate(90deg);
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1>图片相似度对比报告</h1>
        <div class="stats">
            共找到 <strong>{len(pairs)}</strong> 对相似图片
            {metadata_html}
        </div>
    </div>
"""
    
    if not pairs:
        html_content += """
    <div class="no-results">
        <p>未找到相似的图片对</p>
        <p style="font-size: 14px; margin-top: 8px;">请尝试降低相似度阈值</p>
    </div>
"""
    else:
        from collections import defaultdict
        grouped = defaultdict(list)
        for pair in pairs:
            grouped[pair['file1']].append(pair)
        
        global_idx = 1
        for file1, file1_matches in grouped.items():
            if len(file1_matches) > 1:
                sim = file1_matches[0]['similarity']
                if sim >= 95:
                    sim_class = 'high'
                elif sim >= 80:
                    sim_class = 'medium'
                else:
                    sim_class = 'low'
                
                display_path1 = get_display_path(file1)
                is_moved1 = file1 in path_map
                path_class1 = ' moved' if is_moved1 else ''
                img_uri1 = get_image_uri(file1)
                
                html_content += f"""
    <details open>
        <summary>
            #{global_idx}  {html.escape(Path(file1).name)} — {len(file1_matches)} 个匹配
            <span class="similarity {sim_class}" style="float: right;">最高 {sim:.2f}%</span>
        </summary>
"""
                
                for pair in file1_matches:
                    sim = pair['similarity']
                    if sim >= 95:
                        sim_class = 'high'
                    elif sim >= 80:
                        sim_class = 'medium'
                    else:
                        sim_class = 'low'
                    
                    display_path1 = get_display_path(pair['file1'])
                    display_path2 = get_display_path(pair['file2'])
                    is_moved1 = pair['file1'] in path_map
                    is_moved2 = pair['file2'] in path_map
                    path_class1 = ' moved' if is_moved1 else ''
                    path_class2 = ' moved' if is_moved2 else ''
                    
                    img_uri1 = get_image_uri(pair['file1'])
                    img_uri2 = get_image_uri(pair['file2'])
                    
                    moved_note1 = ' <span style="color:#FF9800;">[已移动]</span>' if is_moved1 else ''
                    moved_note2 = ' <span style="color:#FF9800;">[已移动]</span>' if is_moved2 else ''
                    
                    html_content += f"""
        <div class="pair" style="margin-top: 12px;">
            <div class="pair-header">
                <span class="pair-index">#{global_idx} 匹配</span>
                <span class="similarity {sim_class}">{sim:.2f}%</span>
            </div>
            <div class="images">
                <div class="image-container">
                    <div class="label">{html.escape(folder1_label)}{moved_note1}</div>
                    <img src="{html.escape(img_uri1)}" alt="{html.escape(display_path1)}" loading="lazy">
                    <div class="path{path_class1}">{html.escape(display_path1)}</div>
                </div>
                <div class="image-container">
                    <div class="label">{html.escape(folder2_label)}{moved_note2}</div>
                    <img src="{html.escape(img_uri2)}" alt="{html.escape(display_path2)}" loading="lazy">
                    <div class="path{path_class2}">{html.escape(display_path2)}</div>
                </div>
            </div>
        </div>
"""
                    global_idx += 1
                
                html_content += """
    </details>
"""
            else:
                pair = file1_matches[0]
                sim = pair['similarity']
                if sim >= 95:
                    sim_class = 'high'
                elif sim >= 80:
                    sim_class = 'medium'
                else:
                    sim_class = 'low'
                
                display_path1 = get_display_path(pair['file1'])
                display_path2 = get_display_path(pair['file2'])
                is_moved1 = pair['file1'] in path_map
                is_moved2 = pair['file2'] in path_map
                path_class1 = ' moved' if is_moved1 else ''
                path_class2 = ' moved' if is_moved2 else ''
                
                img_uri1 = get_image_uri(pair['file1'])
                img_uri2 = get_image_uri(pair['file2'])
                
                moved_note1 = ' <span style="color:#FF9800;">[已移动]</span>' if is_moved1 else ''
                moved_note2 = ' <span style="color:#FF9800;">[已移动]</span>' if is_moved2 else ''
                
                html_content += f"""
    <div class="pair">
        <div class="pair-header">
            <span class="pair-index">#{global_idx}</span>
            <span class="similarity {sim_class}">{sim:.2f}%</span>
        </div>
        <div class="images">
            <div class="image-container">
                <div class="label">{html.escape(folder1_label)}{moved_note1}</div>
                <img src="{html.escape(img_uri1)}" alt="{html.escape(display_path1)}" loading="lazy">
                <div class="path{path_class1}">{html.escape(display_path1)}</div>
            </div>
            <div class="image-container">
                <div class="label">{html.escape(folder2_label)}{moved_note2}</div>
                <img src="{html.escape(img_uri2)}" alt="{html.escape(display_path2)}" loading="lazy">
                <div class="path{path_class2}">{html.escape(display_path2)}</div>
            </div>
        </div>
    </div>
"""
                global_idx += 1
    
    html_content += """
</body>
</html>
"""
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print(f"HTML报告已生成: {output_file}")


def print_results(pairs, folder1_label='文件夹1', folder2_label='文件夹2'):
    """在控制台打印匹配结果"""
    if not pairs:
        print("\n未找到相似的图片对。")
        return
    
    print(f"\n找到 {len(pairs)} 对相似图片：")
    print("-" * 80)
    
    from collections import defaultdict
    grouped = defaultdict(list)
    for pair in pairs:
        grouped[pair['file1']].append(pair)
    
    global_idx = 1
    for file1, matches in grouped.items():
        print(f"\n#{global_idx} 源文件: {file1}")
        if len(matches) > 1:
            print(f"  共 {len(matches)} 个匹配，按相似度排序：")
        
        for i, pair in enumerate(matches, 1):
            prefix = f"  {i}." if len(matches) > 1 else "  "
            print(f"{prefix} 相似度: {pair['similarity']:.2f}%  ->  {pair['file2']}")
        
        global_idx += len(matches)
    
    print("\n" + "-" * 80)


def main():
    parser = argparse.ArgumentParser(
        description='图片相似度比较工具 - 比较两个文件夹中的图片相似度',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
扫描与过滤:
  --exclude DIR1,DIR2    排除指定子目录（逗号分隔）
  --ext .jpg,.png        只处理指定扩展名（逗号分隔，带点）
  --min-size 800x600     跳过小于此尺寸的图片

匹配模式:
  --top-n N              每张图只保留前 N 个最相似的结果
  --best-only            每张图只保留最匹配的一个（等同于 --top-n 1）
  --match-direction DIR  匹配方向: file1|file2|both (默认: both)

结果导出:
  --csv FILE             导出CSV格式结果
  --json FILE            导出JSON格式结果
  --html FILE            生成HTML对比报告

文件整理:
  --copy DIR             复制匹配图片到指定文件夹
  --move DIR             移动匹配图片到指定文件夹
  --preserve-structure   整理时保留原目录层级结构
  --no-auto-rename       遇到同名文件时覆盖（默认自动重命名）

示例:
  # 基础使用 - 每图只取最佳匹配，导出CSV
  python image_similarity.py -1 ./a -2 ./b --best-only --csv result.csv

  # Top-3匹配 + HTML报告 + 复制保留目录结构
  python image_similarity.py -1 ./a -2 ./b --top-n 3 --html report.html --copy ./out --preserve-structure

  # 精细扫描 - 排除thumbnails目录，只处理jpg/png，最小尺寸1024x768
  python image_similarity.py -1 ./photos -2 ./backup --exclude thumbnails,cache --ext .jpg,.jpeg,.png --min-size 1024x768

  # 移动匹配图片（整理目录用）+ 导出JSON
  python image_similarity.py -1 ./dup -2 ./orig --move ./duplicates --json matches.json

  # 三种算法对比
  python image_similarity.py -1 ./a -2 ./b -a ahash --html ahash.html
  python image_similarity.py -1 ./a -2 ./b -a dhash --html dhash.html
  python image_similarity.py -1 ./a -2 ./b -a phash --html phash.html
        '''
    )
    
    parser.add_argument('-1', '--folder1', required=True, help='第一个图片文件夹路径')
    parser.add_argument('-2', '--folder2', required=True, help='第二个图片文件夹路径')
    parser.add_argument('-a', '--algorithm', default='phash',
                        choices=['ahash', 'dhash', 'phash'],
                        help='哈希算法 (默认: phash)')
    parser.add_argument('-t', '--threshold', type=float, default=90.0,
                        help='相似度阈值，百分比 (默认: 90.0)')
    parser.add_argument('-s', '--hash-size', type=int, default=8,
                        help='哈希尺寸，值越大精度越高但速度越慢 (默认: 8)')
    
    scan_group = parser.add_argument_group('扫描与过滤')
    scan_group.add_argument('--exclude', help='排除的子目录名，逗号分隔')
    scan_group.add_argument('--ext', help='只处理指定扩展名，逗号分隔，如 .jpg,.png')
    scan_group.add_argument('--min-size', help='最小图片尺寸，如 800x600')
    
    match_group = parser.add_argument_group('匹配模式')
    match_group.add_argument('--top-n', type=int, help='每张图保留前N个匹配')
    match_group.add_argument('--best-only', action='store_true', help='每张图只保留最匹配的一个')
    match_group.add_argument('--match-direction', default='both',
                            choices=['file1', 'file2', 'both'],
                            help='匹配过滤的方向 (默认: both)')
    
    export_group = parser.add_argument_group('结果导出')
    export_group.add_argument('--csv', metavar='FILE', help='导出CSV格式结果')
    export_group.add_argument('--json', metavar='FILE', help='导出JSON格式结果')
    export_group.add_argument('--html', metavar='FILE', help='生成HTML对比报告')
    
    organize_group = parser.add_argument_group('文件整理')
    organize_group.add_argument('--copy', metavar='DIR', help='将匹配的图片复制到指定文件夹')
    organize_group.add_argument('--move', metavar='DIR', help='将匹配的图片移动到指定文件夹')
    organize_group.add_argument('--preserve-structure', action='store_true',
                              help='整理文件时保留原目录层级结构')
    organize_group.add_argument('--no-auto-rename', action='store_true',
                              help='遇到同名文件时覆盖（默认自动重命名）')
    
    parser.add_argument('-q', '--quiet', action='store_true', help='静默模式，减少输出')
    
    args = parser.parse_args()
    
    if args.threshold < 0 or args.threshold > 100:
        print("错误: 相似度阈值必须在 0-100 之间", file=sys.stderr)
        sys.exit(1)
    
    if args.hash_size < 4:
        print("错误: 哈希尺寸不能小于 4", file=sys.stderr)
        sys.exit(1)
    
    if args.copy and args.move:
        print("错误: --copy 和 --move 不能同时使用", file=sys.stderr)
        sys.exit(1)
    
    if args.best_only and args.top_n is not None:
        print("错误: --best-only 和 --top-n 不能同时使用", file=sys.stderr)
        sys.exit(1)
    
    exclude_dirs = None
    if args.exclude:
        exclude_dirs = [d.strip() for d in args.exclude.split(',') if d.strip()]
    
    allowed_extensions = None
    if args.ext:
        allowed_extensions = set()
        for ext in args.ext.split(','):
            ext = ext.strip().lower()
            if not ext.startswith('.'):
                ext = '.' + ext
            allowed_extensions.add(ext)
    
    min_size = _parse_size(args.min_size)
    if args.min_size and min_size is None:
        print(f"错误: 无法解析尺寸 '{args.min_size}'，格式应为 宽x高，如 800x600", file=sys.stderr)
        sys.exit(1)
    
    if not args.quiet:
        print(f"正在扫描图片...")
        print(f"  文件夹1: {args.folder1}")
        print(f"  文件夹2: {args.folder2}")
        if exclude_dirs:
            print(f"  排除目录: {', '.join(exclude_dirs)}")
        if allowed_extensions:
            print(f"  限定扩展名: {', '.join(sorted(allowed_extensions))}")
        if min_size:
            print(f"  最小尺寸: {min_size[0]}x{min_size[1]}")
    
    images1 = get_image_files(args.folder1, exclude_dirs=exclude_dirs,
                             allowed_extensions=allowed_extensions, min_size=min_size)
    images2 = get_image_files(args.folder2, exclude_dirs=exclude_dirs,
                             allowed_extensions=allowed_extensions, min_size=min_size)
    
    if not images1:
        print(f"错误: 文件夹1中没有找到图片文件", file=sys.stderr)
        sys.exit(1)
    if not images2:
        print(f"错误: 文件夹2中没有找到图片文件", file=sys.stderr)
        sys.exit(1)
    
    if not args.quiet:
        print(f"  文件夹1找到 {len(images1)} 张图片")
        print(f"  文件夹2找到 {len(images2)} 张图片")
        print(f"\n使用算法: {args.algorithm.upper()} (hash_size={args.hash_size})")
        print(f"相似度阈值: {args.threshold}%")
        
        if args.best_only:
            print(f"匹配模式: 每图只取最佳匹配")
        elif args.top_n:
            print(f"匹配模式: 每图 Top-{args.top_n} 匹配")
        else:
            print(f"匹配模式: 全部匹配")
        
        if args.top_n or args.best_only:
            print(f"匹配方向: {args.match_direction}")
        
        print(f"\n正在计算哈希值...")
    
    hashes1 = compute_hashes(images1, algorithm=args.algorithm, hash_size=args.hash_size, quiet=args.quiet)
    hashes2 = compute_hashes(images2, algorithm=args.algorithm, hash_size=args.hash_size, quiet=args.quiet)
    
    if not args.quiet:
        print(f"  文件夹1: {len(hashes1)} 张图片处理成功")
        print(f"  文件夹2: {len(hashes2)} 张图片处理成功")
        print(f"\n正在比较相似度...")
    
    pairs = find_similar_pairs(hashes1, hashes2, threshold=args.threshold)
    
    if args.best_only:
        pairs = filter_pairs_best_only(pairs, direction=args.match_direction)
    elif args.top_n:
        pairs = filter_pairs_top_n(pairs, top_n=args.top_n, direction=args.match_direction)
    
    if not args.quiet:
        print_results(pairs, folder1_label='文件夹1', folder2_label='文件夹2')
    
    metadata = {
        'algorithm': args.algorithm,
        'threshold': args.threshold,
        'hash_size': args.hash_size
    }
    
    path_map = None
    
    if args.copy:
        path_map = copy_matches(
            pairs, args.copy,
            folder1=args.folder1,
            folder2=args.folder2,
            folder1_name=os.path.basename(args.folder1) or 'folder1',
            folder2_name=os.path.basename(args.folder2) or 'folder2',
            preserve_structure=args.preserve_structure,
            auto_rename=not args.no_auto_rename
        )
    
    if args.move:
        path_map = move_matches(
            pairs, args.move,
            folder1=args.folder1,
            folder2=args.folder2,
            folder1_name=os.path.basename(args.folder1) or 'folder1',
            folder2_name=os.path.basename(args.folder2) or 'folder2',
            preserve_structure=args.preserve_structure,
            auto_rename=not args.no_auto_rename
        )
    
    if args.csv:
        export_csv(pairs, args.csv,
                   algorithm=args.algorithm,
                   threshold=args.threshold,
                   hash_size=args.hash_size)
    
    if args.json:
        export_json(pairs, args.json,
                   algorithm=args.algorithm,
                   threshold=args.threshold,
                   hash_size=args.hash_size,
                   folder1=args.folder1,
                   folder2=args.folder2)
    
    if args.html:
        generate_html_report(pairs, args.html,
                           folder1_label=os.path.basename(args.folder1) or '文件夹1',
                           folder2_label=os.path.basename(args.folder2) or '文件夹2',
                           path_map=path_map,
                           metadata=metadata)
    
    sys.exit(0)


if __name__ == '__main__':
    main()
