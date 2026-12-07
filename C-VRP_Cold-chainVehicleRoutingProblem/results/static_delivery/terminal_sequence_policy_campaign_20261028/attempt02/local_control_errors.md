# 本地控制与交付错误原件登记

停止触发查询为只读元数据检查，已经打印sources及execution信息，随后执行：

```python
print(list(json.loads((p/'plan_workspace/environment_plan.json').read_text()).keys()))
```

原错误：

```text
AttributeError: 'list' object has no attribute 'keys'
```

该查询没有改变数值工作器、计划或输出。其精确发生UTC未单独记录，保持未知；external_stop_reason.json及stop_signal.json记录停止原因和实际发出的信号。

首次停止控制查询同时匹配timeout父进程与Python工作器，断言退出，未发送信号：

```text
AssertionError: [1572342, 1572344]
```

随后仅向精确解释器的Python工作器PID1572344发送一次SIGUSR1。工作器退出1，原始失败单元及completion保持。

停止后的只读报告预览查询因本地终端GBK输出编码不能表示U+2212而退出：

```text
UnicodeEncodeError: 'gbk' codec can't encode character '\u2212' in position 690: illegal multibyte sequence
```

报告UTF-8文件本身已保存，该输出错误未触发任何数值重启或修改数值语义。当前状态前插的第一次补丁仅匹配了行前缀，匹配验证未通过、未修改文件；最终以新状态段字节前插，原历史正文保持。
