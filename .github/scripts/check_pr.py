#!/usr/bin/env python3
"""千里码「Git」一题的自动合并（由 .github/workflows/automerge.yml 调用）。

只通过 GitHub 的接口读 Pull Request 改了什么，不取出、不运行 Pull Request 里的任何代码。规则：
  - 目标是默认分支；只改了 README.md 一个文件；
  - 只加了一行（不删、不改别的行），加在通过列表里，写成“* 用户名”；
  - 用户名符合千里码的规则（2–25 个字，中文、字母、数字、下划线、点、横线），列表里还没有。
符合就合并（合并时带上检查过的那次提交的编号，检查之后又推了新提交的不会被合进去）。
和别人撞在同一行、没法直接合并的，机器人替他把这一行加进列表，再关闭 Pull Request。
不符合的留言说明原因并关闭。

环境变量：GITHUB_TOKEN、REPO（owner/name）、PR（编号；空着就把还开着的 Pull Request 都过一遍）。
"""
import base64, json, os, re, sys, urllib.error, urllib.request

MARKER = '<!-- list:start'
NAME = re.compile(r'^[一-龥A-Za-z0-9_.\-]{2,25}$')      # 和千里码注册时的用户名规则一致
ITEM = re.compile(r'^[*-] ?(\S.*?)\s*$')


def names(readme):
    """通过列表里已有的用户名（标记行之后的列表项）。"""
    lines = readme.split('\n')
    start = next((i for i, l in enumerate(lines) if l.startswith(MARKER)), None)
    if start is None:
        return None
    out = []
    for l in lines[start + 1:]:
        m = ITEM.match(l.strip('\r'))
        if m:
            out.append(m.group(1))
    return out


def added_removed(patch):
    """从 GitHub 给的补丁里取出加的行、删的行。只是把文件末尾补了个换行的那一对（删一行、原样加回）不算。"""
    add, rem = [], []
    for l in (patch or '').split('\n'):
        if l.startswith('+++') or l.startswith('---') or l.startswith('\\'):
            continue
        if l.startswith('+'):
            add.append(l[1:].rstrip('\r'))
        elif l.startswith('-'):
            rem.append(l[1:].rstrip('\r'))
    for r in list(rem):
        if r in add:
            add.remove(r)
            rem.remove(r)
    return [a for a in add if a.strip() != ''], [r for r in rem if r.strip() != '']


def judge(pr, files, base_readme, head_readme):
    """返回 (能不能合并, 用户名或 None, 给人看的原因)。纯函数，测试直接调它。"""
    if pr.get('base_ref') != pr.get('default_branch'):
        return False, None, '请把 Pull Request 发到默认分支 `%s`。' % pr.get('default_branch')
    if len(files) != 1 or files[0].get('filename') != 'README.md':
        return False, None, '只能改 `README.md` 这一个文件，这次改了 %d 个文件。' % len(files)
    f = files[0]
    if f.get('status') != 'modified':
        return False, None, '`README.md` 只能修改，不能删除、改名或重建。'
    if 'patch' not in f:
        return False, None, '读不到这次改动的内容（改动太大了）。只需要在通过列表最后加一行。'
    add, rem = added_removed(f['patch'])
    if rem:
        return False, None, '请不要删除或改动已有的内容（这次动了 %d 行）。只需要在通过列表最后**另起一行**加上你的用户名。' % len(rem)
    if len(add) != 1:
        return False, None, '只能加一行，这次加了 %d 行。' % len(add)
    m = ITEM.match(add[0].strip())
    if not m or add[0] != add[0].lstrip():
        return False, None, '加的这一行要写成 `* 你的用户名`（星号、一个空格、用户名，顶格写）。'
    name = m.group(1)
    if not NAME.match(name):
        return False, None, '用户名要和你在千里码的用户名一样：2–25 个字，只能有中文、字母、数字、下划线、点、横线。'
    have = names(base_readme)
    if have is None or names(head_readme) is None:
        return False, None, '找不到通过列表的标记行，请不要改动它。'
    if name in have:
        return False, name, '`%s` 已经在通过列表里了，不用再加。直接回千里码提交就行。' % name
    head_lines = head_readme.split('\n')
    start = next(i for i, l in enumerate(head_lines) if l.startswith(MARKER))
    if not any(ITEM.match(l.strip('\r')) and ITEM.match(l.strip('\r')).group(1) == name for l in head_lines[start + 1:]):
        return False, None, '请把你的用户名加在**通过列表**里（标记行的后面、列表的最后）。'
    return True, name, ''


# ---------------- 下面是和 GitHub 打交道的部分 ----------------
API = 'https://api.github.com'


def call(method, path, body=None, ok=(200, 201, 204)):
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode('utf-8'),
                                 headers={'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN'], 'Accept': 'application/vnd.github+json',
                                          'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'welcome2git-automerge'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            data = json.loads(raw)
        except ValueError:
            data = {'message': raw[:200].decode('utf-8', 'replace')}
        return e.code, data


def readme_at(repo, ref):
    code, d = call('GET', '/repos/%s/contents/README.md?ref=%s' % (repo, ref))
    if code != 200 or d.get('encoding') != 'base64':
        return None, None
    return base64.b64decode(d['content']).decode('utf-8', 'replace'), d['sha']


def main():
    repo = os.environ['REPO']
    if os.environ.get('PR', '').strip():
        return handle(repo, int(os.environ['PR']))
    # 补扫：把还开着的 Pull Request 都过一遍（最多 100 个），一个出错不耽误别的
    code, prs = call('GET', '/repos/%s/pulls?state=open&per_page=100&sort=created&direction=asc' % repo)
    if code != 200:
        sys.exit('列不出打开的 Pull Request：%s' % code)
    failed = 0
    for p in prs:
        try:
            handle(repo, p['number'])
        except SystemExit as e:
            failed += 1
            print('#%d 出错：%s' % (p['number'], e))
    print('补扫了 %d 个，出错 %d 个' % (len(prs), failed))
    if failed:
        sys.exit(1)


def handle(repo, n):
    code, p = call('GET', '/repos/%s/pulls/%d' % (repo, n))
    if code != 200:
        sys.exit('读不到 Pull Request：%s %s' % (code, p))
    if p['state'] != 'open':
        print('已经不是打开状态，不处理')
        return
    head_sha, author = p['head']['sha'], p['user']['login']
    default = p['base']['repo']['default_branch']
    code, files = call('GET', '/repos/%s/pulls/%d/files?per_page=100' % (repo, n))
    if code != 200:
        sys.exit('读不到改动的文件：%s' % code)
    base_readme, _ = readme_at(repo, default)
    head_readme, _ = readme_at(repo, head_sha)        # 用提交编号读，读到的就是检查的那一版
    if head_readme is None:                           # fork 里的提交按编号读不到时，按 Pull Request 的引用读，再确认这期间没有推新提交
        head_readme, _ = readme_at(repo, 'refs/pull/%d/head' % n)
        code2, p2 = call('GET', '/repos/%s/pulls/%d' % (repo, n))
        if code2 != 200 or p2['head']['sha'] != head_sha:
            print('检查期间推了新提交，等新的一次检查')
            return
    if base_readme is None or head_readme is None:
        ok, name, why = False, None, '读不到 `README.md`（是不是把它删了或改成了别的东西）。'
    else:
        ok, name, why = judge({'base_ref': p['base']['ref'], 'default_branch': default}, files, base_readme, head_readme)

    def say(text):
        call('POST', '/repos/%s/issues/%d/comments' % (repo, n), {'body': text})

    def close():
        call('PATCH', '/repos/%s/pulls/%d' % (repo, n), {'state': 'closed'})

    if not ok:
        say('@%s 这个 Pull Request 没有通过自动检查：\n\n%s\n\n改好之后重新发一个 Pull Request 就行（或者在这个分支上再提交一次，然后重新打开它）。怎么做见 README 的「怎么做」一节。' % (author, why))
        close()
        print('拒绝：', why)
        return
    code, d = call('PUT', '/repos/%s/pulls/%d/merge' % (repo, n), {'merge_method': 'merge', 'sha': head_sha, 'commit_title': 'add %s (#%d)' % (name, n)})
    if code == 200 and d.get('merged'):
        say('@%s 已合并，`%s` 进了通过列表。现在回千里码「Git」这道题的页面提交就行（答案框里随便填）；合并后要等几分钟千里码才查得到。' % (author, name))
        print('已合并', name)
        return
    if code == 409:       # 检查之后又推了新的提交
        print('合并时提交编号对不上（刚推了新提交），等新的一次检查')
        return
    # 多半是和别人改到了同一行（大家都往文件最后加），没法直接合并：替他加进去
    for _ in range(3):
        cur, sha = readme_at(repo, default)
        if cur is None:
            break
        if name in (names(cur) or []):
            done = 200
        else:
            new = cur + ('' if cur.endswith('\n') else '\n') + '* %s\n' % name
            done, _d = call('PUT', '/repos/%s/contents/README.md' % repo,
                            {'message': 'add %s (#%d)\n\nCo-authored-by: %s <%d+%s@users.noreply.github.com>' % (name, n, author, p['user']['id'], author),
                             'content': base64.b64encode(new.encode('utf-8')).decode('ascii'), 'sha': sha, 'branch': default})
        if done in (200, 201):
            say('@%s 你的改动是对的，但和别人撞在了同一行（你 fork 之后列表又加了人），没法直接合并。机器人已经替你把 `%s` 加进了通过列表，这个 Pull Request 就关掉了。\n\n'
                '现在回千里码「Git」这道题的页面提交就行；合并后要等几分钟千里码才查得到。\n\n想自己解决这种冲突的话：在 GitHub 上点 fork 页面的 **Sync fork**，或者本地 `git pull upstream %s` 之后再改。' % (author, name, default))
            close()
            print('替他加进了列表', name)
            return
    sys.exit('合并失败，也没能替他加进列表：%s %s' % (code, d))


if __name__ == '__main__':
    main()
