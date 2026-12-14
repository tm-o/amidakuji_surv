
import os
import base64
import string
from collections import deque

from flask import Flask, request, jsonify, Response, stream_with_context

app = Flask(__name__)
MAX_FILE_BYTES = 18 * 1024 * 1024


# ==================================================
# 状態・操作の準備
# ==================================================

def create_operations(n, allow_loop):
    operations = []

    # 値 i と i+1 を交換する操作
    for i in range(n - 1):
        table = bytearray(range(256))

        a = ord(str(i + 1))
        b = ord(str(i + 2))

        table[a], table[b] = table[b], table[a]

        operations.append((
            string.ascii_lowercase[i],
            bytes(table)
        ))

    # 端ループ操作 (N と 1)
    if allow_loop:
        table = bytearray(range(256))

        a = ord(str(n))
        b = ord("1")

        table[a], table[b] = table[b], table[a]

        operations.append((
            string.ascii_lowercase[n - 1],
            bytes(table)
        ))

    return operations


# ==================================================
# BFS
# ==================================================

def bfs_until_target(start, target, operations):

    dist = {start: 0}
    queue = deque([start])

    target_dist = 0 if start == target else None

    while queue:
        curr = queue.popleft()
        curr_d = dist[curr]

        if target_dist is not None and curr_d >= target_dist:
            break

        for _, table in operations:

            nxt = curr.translate(table)

            if nxt not in dist:
                nxt_d = curr_d + 1

                dist[nxt] = nxt_d
                queue.append(nxt)

                if nxt == target:
                    target_dist = nxt_d

    return dist, target_dist


def bfs_to_depth(start, max_depth, operations):

    dist = {start: 0}
    order = [start]
    queue = deque([start])

    while queue:
        curr = queue.popleft()
        curr_d = dist[curr]

        if curr_d >= max_depth:
            continue

        for _, table in operations:

            nxt = curr.translate(table)

            if nxt not in dist:
                dist[nxt] = curr_d + 1
                order.append(nxt)
                queue.append(nxt)

    return dist, order


# ==================================================
# 全最短ルート数の計算
# ==================================================

def calculate_path_counts(
    start,
    target,
    dist_start,
    dist_target,
    target_order,
    operations,
    shortest_dist
):

    ways = {target: 1}

    # targetからの距離が小さい順に処理
    for state in target_order:

        if state == target:
            continue

        dt = dist_target[state]
        ds = dist_start.get(state)

        if ds is None or ds + dt != shortest_dist:
            continue

        total = 0

        for _, table in operations:

            nxt = state.translate(table)

            if (
                dist_target.get(nxt) == dt - 1
                and dist_start.get(nxt) == ds + 1
            ):
                total += ways.get(nxt, 0)

        if total:
            ways[state] = total

    return ways.get(start, 0), ways


# ==================================================
# 全最短ルートの逐次生成
# ==================================================

def generate_all_paths(
    start,
    target,
    dist_start,
    dist_target,
    ways,
    operations,
    shortest_dist
):

    path = []

    def dfs(curr):

        if curr == target:
            yield " -> ".join(path)
            return

        curr_d = dist_start[curr]

        for op_name, table in operations:

            nxt = curr.translate(table)

            if (
                dist_start.get(nxt) == curr_d + 1
                and dist_target.get(nxt) == shortest_dist - curr_d - 1
                and ways.get(nxt, 0) > 0
            ):

                path.append(op_name)

                yield from dfs(nxt)

                path.pop()

    yield from dfs(start)


# ==================================================
# Base64の分割エンコード
# ==================================================

def encode_base64_stream(chunks):

    pending = b""

    for chunk in chunks:

        data = pending + chunk

        usable = (len(data) // 3) * 3

        if usable:
            yield base64.b64encode(data[:usable])

        pending = data[usable:]

    if pending:
        yield base64.b64encode(pending)


# ==================================================
# メイン処理
# ==================================================

def calculate(target_str, allow_loop):

    n = len(target_str)

    start = "".join(str(i) for i in range(1, n + 1)).encode()
    target = target_str.encode()

    if sorted(target) != sorted(start):
        return None, "1からNまでの数字を重複なく指定してください。"

    operations = create_operations(n, allow_loop)

    # 1. 初期状態からBFS
    dist_start, shortest_dist = bfs_until_target(
        start,
        target,
        operations
    )

    if shortest_dist is None:
        return None, "到達不可能な置換です。"

    # 2. 目的状態から必要な深さまでBFS
    dist_target, target_order = bfs_to_depth(
        target,
        shortest_dist,
        operations
    )

    # 3. 全最短ルート数を計算
    total_paths, ways = calculate_path_counts(
        start,
        target,
        dist_start,
        dist_target,
        target_order,
        operations,
        shortest_dist
    )

    result = {
        "start": start,
        "target": target,
        "operations": operations,
        "dist_start": dist_start,
        "dist_target": dist_target,
        "ways": ways,
        "shortest_dist": shortest_dist,
        "total_paths": total_paths
    }

    return result, None


# ==================================================
# API
# ==================================================

@app.route("/calculate", methods=["POST"])
def process():

    data = request.get_json(silent=True) or {}

    target_str = str(data.get("target_str", "")).strip()
    allow_loop = data.get("allow_loop", True)

    print("=== REQUEST ===", flush=True)
    print(f"target_str: {target_str}", flush=True)
    print(f"allow_loop: {allow_loop}", flush=True)

    if (
        not target_str
        or not target_str.isascii()
        or not target_str.isdigit()
        or not 2 <= len(target_str) <= 9
    ):
        return jsonify({
            "status": "error",
            "message": "2桁〜9桁の数字列を指定してください。"
        }), 400

    if not isinstance(allow_loop, bool):
        return jsonify({
            "status": "error",
            "message": "allow_loopにはtrueまたはfalseを指定してください。"
        }), 400

    result, error = calculate(target_str, allow_loop)

    if error:
        return jsonify({
            "status": "error",
            "message": error
        }), 400

    n = len(target_str)

    start = result["start"]
    target = result["target"]

    operations = result["operations"]

    dist_start = result["dist_start"]
    dist_target = result["dist_target"]

    ways = result["ways"]

    shortest_dist = result["shortest_dist"]
    total_paths = result["total_paths"]

    # 凡例
    legend = []

    for i in range(n - 1):
        legend.append(
            f"  {string.ascii_lowercase[i]} : "
            f"{i + 1} 番目 と {i + 2} 番目の値を入れ替え"
        )

    if allow_loop:
        legend.append(
            f"  {string.ascii_lowercase[n - 1]} : "
            f"{n} 番目 と 1 番目の値を入れ替え (端ループ)"
        )

    rule_name = (
        "端ループあり（円形あみだ）"
        if allow_loop
        else "端ループなし（通常あみだ）"
    )

    filename = f"paths_{target_str}.txt"

    header = (
        "==================================================\n"
        f"  あみだくじ最短ルート探索結果 ({n}次)\n"
        "==================================================\n"
        f"適用ルール : {rule_name}\n"
        f"目的の置換 : {target_str}\n"
        f"最短手数   : {shortest_dist} 手\n"
        f"全ルート数 : {total_paths} 通り\n\n"
        "【操作記号の凡例】\n"
        + "\n".join(legend)
        + "\n\n"
        "==================================================\n"
        "【全最短ルート一覧】\n"
        "==================================================\n"
    )

        # ==================================================
    # 上限付きテキスト生成
    # ==================================================

    stats = {
        "included_count": 0,
        "file_bytes": 0,
        "truncated": False
    }

    def text_chunks():
        header_bytes = header.encode("utf-8")

        stats["file_bytes"] = len(header_bytes)
        yield header_bytes

        paths = generate_all_paths(
            start,
            target,
            dist_start,
            dist_target,
            ways,
            operations,
            shortest_dist
        )

        for i, path in enumerate(paths, 1):
            line = f"[{i}] {path}\n".encode("utf-8")

            # 上限を超えるなら、次の経路から出力しない
            if stats["file_bytes"] + len(line) > MAX_FILE_BYTES:
                stats["truncated"] = True
                break

            stats["file_bytes"] += len(line)
            stats["included_count"] += 1

            yield line

    # ==================================================
    # Base64 JSONレスポンス
    # ==================================================

    def response_generator():
        yield (
            '{"status":"success",'
            f'"filename":"{filename}",'
            f'"count":{total_paths},'
            f'"dist":{shortest_dist},'
            '"file_data":"'
        ).encode("utf-8")

        yield from encode_base64_stream(text_chunks())

        # ファイル生成完了後に統計情報を追加
        yield (
            '",'
            f'"included_count":{stats["included_count"]},'
            f'"file_bytes":{stats["file_bytes"]},'
            f'"truncated":{str(stats["truncated"]).lower()}'
            '}'
        ).encode("utf-8")

    return Response(
        stream_with_context(response_generator()),
        mimetype="application/json"
    )


# ==================================================
# 起動
# ==================================================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port
    )
