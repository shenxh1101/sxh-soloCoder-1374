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
from pathlib import Path
from PIL import Image

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff', '.tif'}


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
    
    # 计算DCT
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
    
    # 构建像素矩阵
    matrix = []
    for i in range(size):
        row = pixels[i * size:(i + 1) * size]
        matrix.append([float(p) for p in row])
    
    # 执行DCT
    dct_result = dct_2d(matrix, size)
    
    # 取左上角 hash_size x hash_size 的低频部分（跳过DC分量）
    dct_low = []
    for i in range(hash_size):
        for j in range(hash_size):
            dct_low.append(dct_result[i][j])
    
    # 计算均值（跳过第一个DC分量）
    avg = sum(dct_low[1:]) / (len(dct_low) - 1)
    
    # 生成哈希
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


def get_image_files(folder):
    """获取文件夹中所有图片文件"""
    image_files = []
    folder_path = Path(folder)
    if not folder_path.exists():
        print(f"警告: 文件夹不存在: {folder}", file=sys.stderr)
        return image_files
    
    for root, dirs, files in os.walk(folder_path):
        for file in files:
            ext = Path(file).suffix.lower()
            if ext in IMAGE_EXTENSIONS:
                image_files.append(Path(root) / file)
    return sorted(image_files)


def compute_hashes(image_files, algorithm='phash', hash_size=8):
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
    
    for img_path in image_files:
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


def copy_matches(pairs, output_dir, folder1_name='folder1', folder2_name='folder2'):
    """将匹配的图片复制到输出文件夹"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    dir1 = output_path / folder1_name
    dir2 = output_path / folder2_name
    dir1.mkdir(exist_ok=True)
    dir2.mkdir(exist_ok=True)
    
    copied = set()
    
    for pair in pairs:
        src1 = Path(pair['file1'])
        src2 = Path(pair['file2'])
        
        dst1 = dir1 / src1.name
        dst2 = dir2 / src2.name
        
        if str(src1) not in copied:
            shutil.copy2(src1, dst1)
            copied.add(str(src1))
        if str(src2) not in copied:
            shutil.copy2(src2, dst2)
            copied.add(str(src2))
    
    print(f"已复制 {len(copied)} 张图片到 {output_dir}")


def move_matches(pairs, output_dir, folder1_name='folder1', folder2_name='folder2'):
    """将匹配的图片移动到输出文件夹"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    dir1 = output_path / folder1_name
    dir2 = output_path / folder2_name
    dir1.mkdir(exist_ok=True)
    dir2.mkdir(exist_ok=True)
    
    moved = set()
    
    for pair in pairs:
        src1 = Path(pair['file1'])
        src2 = Path(pair['file2'])
        
        dst1 = dir1 / src1.name
        dst2 = dir2 / src2.name
        
        if str(src1) not in moved and src1.exists():
            shutil.move(str(src1), str(dst1))
            moved.add(str(src1))
        if str(src2) not in moved and src2.exists():
            shutil.move(str(src2), str(dst2))
            moved.add(str(src2))
    
    print(f"已移动 {len(moved)} 张图片到 {output_dir}")


def generate_html_report(pairs, output_file, folder1_label='文件夹1', folder2_label='文件夹2'):
    """生成HTML对比报告"""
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
        .no-results {{
            text-align: center;
            padding: 60px 20px;
            color: #999;
            font-size: 16px;
        }}
    </style>
</head>
<body>
    <div class="header">
        <h1>图片相似度对比报告</h1>
        <div class="stats">
            共找到 <strong>{len(pairs)}</strong> 对相似图片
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
        for idx, pair in enumerate(pairs, 1):
            sim = pair['similarity']
            if sim >= 95:
                sim_class = 'high'
            elif sim >= 80:
                sim_class = 'medium'
            else:
                sim_class = 'low'
            
            file1_path = os.path.abspath(pair['file1'])
            file2_path = os.path.abspath(pair['file2'])
            
            # 使用 file URI 以便在本地浏览器中查看
            file1_uri = 'file:///' + file1_path.replace('\\', '/')
            file2_uri = 'file:///' + file2_path.replace('\\', '/')
            
            html_content += f"""
    <div class="pair">
        <div class="pair-header">
            <span class="pair-index">#{idx}</span>
            <span class="similarity {sim_class}">{sim:.2f}%</span>
        </div>
        <div class="images">
            <div class="image-container">
                <div class="label">{html.escape(folder1_label)}</div>
                <img src="{html.escape(file1_uri)}" alt="{html.escape(pair['file1'])}" loading="lazy">
                <div class="path">{html.escape(file1_path)}</div>
            </div>
            <div class="image-container">
                <div class="label">{html.escape(folder2_label)}</div>
                <img src="{html.escape(file2_uri)}" alt="{html.escape(pair['file2'])}" loading="lazy">
                <div class="path">{html.escape(file2_path)}</div>
            </div>
        </div>
    </div>
"""
    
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
    
    for idx, pair in enumerate(pairs, 1):
        print(f"\n#{idx}  相似度: {pair['similarity']:.2f}%")
        print(f"  {folder1_label}: {pair['file1']}")
        print(f"  {folder2_label}: {pair['file2']}")
    
    print("\n" + "-" * 80)


def main():
    parser = argparse.ArgumentParser(
        description='图片相似度比较工具 - 比较两个文件夹中的图片相似度',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  # 使用pHash算法，阈值90%
  python image_similarity.py --folder1 ./photos1 --folder2 ./photos2
  
  # 使用dHash算法，阈值85%
  python image_similarity.py -1 ./a -2 ./b --algorithm dhash --threshold 85
  
  # 生成HTML报告并复制匹配图片
  python image_similarity.py -1 ./dir1 -2 ./dir2 --html report.html --copy ./matches
  
  # 三种算法都试试
  python image_similarity.py -1 ./dir1 -2 ./dir2 --algorithm ahash
  python image_similarity.py -1 ./dir1 -2 ./dir2 --algorithm dhash
  python image_similarity.py -1 ./dir1 -2 ./dir2 --algorithm phash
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
    parser.add_argument('--html', metavar='FILE', help='生成HTML对比报告到指定文件')
    parser.add_argument('--copy', metavar='DIR', help='将匹配的图片复制到指定文件夹')
    parser.add_argument('--move', metavar='DIR', help='将匹配的图片移动到指定文件夹')
    parser.add_argument('-q', '--quiet', action='store_true', help='静默模式，减少输出')
    
    args = parser.parse_args()
    
    # 验证输入
    if args.threshold < 0 or args.threshold > 100:
        print("错误: 相似度阈值必须在 0-100 之间", file=sys.stderr)
        sys.exit(1)
    
    if args.hash_size < 4:
        print("错误: 哈希尺寸不能小于 4", file=sys.stderr)
        sys.exit(1)
    
    if args.copy and args.move:
        print("错误: --copy 和 --move 不能同时使用", file=sys.stderr)
        sys.exit(1)
    
    # 获取图片文件
    if not args.quiet:
        print(f"正在扫描图片...")
        print(f"  文件夹1: {args.folder1}")
        print(f"  文件夹2: {args.folder2}")
    
    images1 = get_image_files(args.folder1)
    images2 = get_image_files(args.folder2)
    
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
        print(f"\n正在计算哈希值...")
    
    # 计算哈希
    hashes1 = compute_hashes(images1, algorithm=args.algorithm, hash_size=args.hash_size)
    hashes2 = compute_hashes(images2, algorithm=args.algorithm, hash_size=args.hash_size)
    
    if not args.quiet:
        print(f"  文件夹1: {len(hashes1)} 张图片处理成功")
        print(f"  文件夹2: {len(hashes2)} 张图片处理成功")
    
    # 查找相似对
    if not args.quiet:
        print(f"\n正在比较相似度...")
    
    pairs = find_similar_pairs(hashes1, hashes2, threshold=args.threshold)
    
    # 打印结果
    if not args.quiet:
        print_results(pairs, folder1_label='文件夹1', folder2_label='文件夹2')
    
    # 生成HTML报告
    if args.html:
        generate_html_report(pairs, args.html, 
                           folder1_label=os.path.basename(args.folder1) or '文件夹1',
                           folder2_label=os.path.basename(args.folder2) or '文件夹2')
    
    # 复制或移动匹配图片
    if args.copy:
        copy_matches(pairs, args.copy,
                    folder1_name=os.path.basename(args.folder1) or 'folder1',
                    folder2_name=os.path.basename(args.folder2) or 'folder2')
    
    if args.move:
        move_matches(pairs, args.move,
                    folder1_name=os.path.basename(args.folder1) or 'folder1',
                    folder2_name=os.path.basename(args.folder2) or 'folder2')
    
    # 返回退出码
    if not pairs:
        sys.exit(0)
    else:
        sys.exit(0)


if __name__ == '__main__':
    main()
