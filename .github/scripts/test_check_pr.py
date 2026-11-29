#!/usr/bin/env python3
"""check_pr.py 里判断规则的测试。不联网。跑法：python3 .github/scripts/test_check_pr.py"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_pr import judge, names, added_removed  # noqa: E402

BASE = '# welcome2git\n\n说明\n\n## 通过列表\n\n<!-- list:start（……） -->\n* alice\n* 食年\n'
PR = {'base_ref': 'main', 'default_branch': 'main'}


def f(patch, name='README.md', status='modified'):
    return [{'filename': name, 'status': status, 'patch': patch}]


def run(title, want_ok, files, head, pr=PR, base=BASE, want_name=None):
    ok, name, why = judge(pr, files, base, head)
    good = ok == want_ok and (want_name is None or name == want_name)
    print('%s %s → %s%s' % ('对  ' if good else '不对', title, '合并' if ok else '拒绝', '' if ok else '：' + why))
    return good


cases = []
P = '@@ -7,3 +7,4 @@ 说明\n <!-- list:start（……） -->\n * alice\n * 食年\n'
cases.append(run('正常：在最后加一行', True, f(P + '+* bob'), BASE + '* bob\n', want_name='bob'))
cases.append(run('正常：中文用户名', True, f(P + '+* 码农小李'), BASE + '* 码农小李\n', want_name='码农小李'))
cases.append(run('正常：带点、横线、下划线', True, f(P + '+* a.b-c_d'), BASE + '* a.b-c_d\n', want_name='a.b-c_d'))
cases.append(run('正常：用横线做列表符号', True, f(P + '+- bob'), BASE + '- bob\n', want_name='bob'))
nonl = BASE.rstrip('\n')
cases.append(run('正常：原文件末尾没有换行，补换行又加一行', True,
                 f('@@ -8,2 +8,3 @@\n * alice\n-* 食年\n\\ No newline at end of file\n+* 食年\n+* bob\n'), nonl + '\n* bob\n', base=nonl, want_name='bob'))
cases.append(run('空列表里加第一个', True, f('@@ -7 +7,2 @@\n <!-- list:start（……） -->\n+* bob'),
                 '# t\n\n<!-- list:start（……） -->\n* bob\n', base='# t\n\n<!-- list:start（……） -->\n', want_name='bob'))
cases.append(run('发到别的分支', False, f(P + '+* bob'), BASE + '* bob\n', pr={'base_ref': 'dev', 'default_branch': 'main'}))
cases.append(run('改了别的文件', False, f('@@ -0,0 +1 @@\n+x', name='a.txt', status='added'), BASE))
cases.append(run('改了工作流', False, f('@@ -1 +1 @@\n-a\n+b', name='.github/workflows/automerge.yml'), BASE))
cases.append(run('两个文件', False, f(P + '+* bob') + f('+x', name='b.txt', status='added'), BASE + '* bob\n'))
cases.append(run('删掉了 README', False, f('@@ -1 +0,0 @@\n-x', status='removed'), BASE))
cases.append(run('把 README 改名', False, f('', status='renamed'), BASE))
cases.append(run('删了别人', False, f('@@ -8,2 +8,2 @@\n-* alice\n * 食年\n+* bob'), BASE.replace('* alice\n', '') + '* bob\n'))
cases.append(run('把别人改成自己', False, f('@@ -8,2 +8,2 @@\n-* alice\n+* bob\n * 食年'), BASE.replace('alice', 'bob')))
cases.append(run('加了两行', False, f(P + '+* bob\n+* carol'), BASE + '* bob\n* carol\n'))
cases.append(run('没写星号', False, f(P + '+bob'), BASE + 'bob\n'))
cases.append(run('行首缩进', False, f(P + '+  * bob'), BASE + '  * bob\n'))
cases.append(run('带链接', False, f(P + '+* [bob](http://x.example)'), BASE + '* [bob](http://x.example)\n'))
cases.append(run('带 HTML', False, f(P + '+* <b>bob</b>'), BASE + '* <b>bob</b>\n'))
cases.append(run('带空格的两个词', False, f(P + '+* bob smith'), BASE + '* bob smith\n'))
cases.append(run('只有一个字', False, f(P + '+* b'), BASE + '* b\n'))
cases.append(run('26 个字', False, f(P + '+* ' + 'a' * 26), BASE + '* ' + 'a' * 26 + '\n'))
cases.append(run('已经在列表里', False, f(P + '+* alice'), BASE + '* alice\n', want_name='alice'))
cases.append(run('加在标记行前面', False, f('@@ -4,3 +4,4 @@\n 说明\n+* bob\n \n ## 通过列表'), BASE.replace('说明\n', '说明\n* bob\n')))
cases.append(run('把标记行删了再加', False, f('@@ -7,3 +7,3 @@\n-<!-- list:start（……） -->\n * alice\n * 食年\n+* bob'),
                 BASE.replace('<!-- list:start（……） -->\n', '') + '* bob\n'))
cases.append(run('补丁太大读不到', False, [{'filename': 'README.md', 'status': 'modified'}], BASE))
cases.append(run('零改动', False, f(''), BASE))
assert names(BASE) == ['alice', '食年'] and names('没有标记') is None
assert added_removed('@@ -1 +1,2 @@\n-a\n\\ No newline at end of file\n+a\n+* b') == (['* b'], [])
print('全部符合预期' if all(cases) else '有 %d 条不符合预期' % cases.count(False))
sys.exit(0 if all(cases) else 1)
