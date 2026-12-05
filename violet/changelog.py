"""Release notes shown by the Support → 更新公告 entry.

Maintenance rule: every user-visible addition, removal or fix must be appended
here in the same change, using [+] / [-] / [/] prefixes.
"""

from __future__ import annotations


CHANGELOG_HTML = """
<html><head><style>
body { color:#31566D; font-size:12px; line-height:1.65; }
h2 { color:#12344D; font-size:15px; margin:18px 0 6px 0; }
p.lead { color:#527C97; font-size:11px; margin:0 0 10px 0; }
span.latest { color:#1B6FB5; font-size:10px; }
span.add { color:#1B8F78; font-weight:700; }
span.del { color:#C45353; font-weight:700; }
span.fix { color:#B8791E; font-weight:700; }
ul { margin:4px 0 14px 0; }
li { margin:3px 0; }
</style></head><body>
<p class="lead">从初版到当前版本，按功能批次从新到旧整理。批次号按提交顺序编号，不代表 exe 内部版本号。</p>

<h2>v2.1.0 · 批次 92 <span class="latest">（最新）</span></h2>
<ul>
<li><span class="add">[+]</span> 疲劳机制改为无规律：不再固定“每 N 题”，改成每题按概率随机触发。</li>
<li><span class="add">[+]</span> 疲劳停顿本身也随机，基准值上下浮动约 0.65–1.45 倍。</li>
<li><span class="fix">[/]</span> 连续多题没触发时概率缓慢上升，触发后重置，减少机械感。</li>
</ul>

<h2>v2.1.0 · 批次 91</h2>
<ul>
<li><span class="add">[+]</span> 针对这次作业错题补充单选易混点：理论创新“两个结合”、党的领导“最高原则”、政治本色“使命担当”。</li>
<li><span class="add">[+]</span> 判断补充“腐败是最大风险/威胁/挑战”应判“对”的知识提示。</li>
<li><span class="fix">[/]</span> 多选 10/10 保持原策略不动，只改单选的易混概念提示。</li>
</ul>

<h2>v2.1.0 · 批次 90</h2>
<ul>
<li><span class="fix">[/]</span> 修复实时解析把“100,100,150,200”坐标行重复当成 A–D 选项，显示成 12 个选项。</li>
<li><span class="fix">[/]</span> 结构化提示里的“题干文字 / 题型 / 选项数量 / 答案 / 解析 / 置信度”不再混进题干。</li>
<li><span class="fix">[/]</span> 同一字母只保留真正的选项正文；重复行取更完整的文字，纯坐标行丢弃。</li>
</ul>

<h2>v2.1.0 · 批次 89</h2>
<ul>
<li><span class="fix">[/]</span> 模拟真人面板滚轮只负责上下滚动列表，不再误改滑杆数值。</li>
<li><span class="fix">[/]</span> 滑杆吞掉滚轮事件后继续向父级传递，面板仍能正常翻页。</li>
</ul>

<h2>v2.1.0 · 批次 88</h2>
<ul>
<li><span class="add">[+]</span> 「模拟真人设置」按钮后增加启用状态：绿色 ✓ 已启用 / 红色 × 未启用。</li>
<li><span class="fix">[/]</span> 在设置面板里切换启用开关后，状态立即同步，无需重开页面。</li>
</ul>

<h2>v2.1.0 · 批次 87</h2>
<ul>
<li><span class="fix">[/]</span> 修复模拟真人面板滑杆拖不动：不再依赖 QSlider 默认样式命中区，鼠标按下/拖动按可见轨道位置直接映射数值。</li>
<li><span class="fix">[/]</span> 松开鼠标后滑杆停止拖动，数值与输入框同步。</li>
</ul>

<h2>v2.1.0 · 批次 86</h2>
<ul>
<li><span class="add">[+]</span> 模拟真人每个设置行加悬浮微交互：轻微上浮、阴影加深、玻璃边缘提亮。</li>
<li><span class="add">[+]</span> 每个可调数值都能点击就地输入，回车/失焦提交，自动夹在范围内。</li>
<li><span class="fix">[/]</span> 数值输入与滑杆双向同步；输入后立即写回设置。</li>
</ul>

<h2>v2.1.0 · 批次 85</h2>
<ul>
<li><span class="add">[+]</span> 模拟真人面板「完成」按钮跟随鼠标做轻微 3D 倾斜，最大约 5°，移出平滑恢复。</li>
<li><span class="fix">[/]</span> 倾斜只作用于绘制，不改变按钮命中区域，仍能正常点击。</li>
</ul>

<h2>v2.1.0 · 批次 84</h2>
<ul>
<li><span class="fix">[/]</span> 模拟真人面板的「完成」按钮改为蓝白渐变液态玻璃胶囊，深蓝字 + 白色高光边。</li>
</ul>

<h2>v2.1.0 · 批次 83</h2>
<ul>
<li><span class="fix">[/]</span> 「模拟真人」入口改成更明显的液态玻璃按钮：蓝色渐变、滑块图标、加高到 38px。</li>
<li><span class="fix">[/]</span> 文案改为「模拟真人设置 · 节奏 / 误差」，一眼能看出不是普通开关。</li>
</ul>

<h2>v2.1.0 · 批次 82</h2>
<ul>
<li><span class="add">[+]</span> 模拟真人面板改为半透明液态玻璃背景：先截取父页面，轻量降采样模糊后作为背板，控件和文字保持锐利。</li>
<li><span class="fix">[/]</span> 不在控件上叠加 QGraphicsBlurEffect，不用磨砂/高斯模糊控件；只模糊背景层。</li>
<li><span class="fix">[/]</span> 面板已打开时再次点击「模拟真人」只置顶，不重复截取自己。</li>
</ul>

<h2>v2.1.0 · 批次 81</h2>
<ul>
<li><span class="add">[+]</span> 新增「模拟真人」液态玻璃设置面板：列表行修改思考停顿、选项间隔、翻页停顿、疲劳停顿/间隔。</li>
<li><span class="fix">[/]</span> 「随机误差」收进模拟真人模式，只保留正确答案选项内随机点击，不改变答案。</li>
<li><span class="add">[+]</span> 启用后，点击延迟改用思考停顿，多选选项间隔、自动翻页和每 N 题疲劳停顿一起生效。</li>
</ul>

<h2>v2.1.0 · 批次 80</h2>
<ul>
<li><span class="add">[+]</span> 实时识题新增「随机误差：在正确答案选项内随机点击」，只随机点击位置，不改变答案。</li>
<li><span class="add">[+]</span> 优先在 UI XML 的选项行内取点；没有 bounds 时在选项中心附近小范围随机。</li>
<li><span class="fix">[/]</span> 单选/多选/判断都支持，并作用于二次审查补点；默认关闭，设置会记住。</li>
</ul>

<h2>v2.1.0 · 批次 79</h2>
<ul>
<li><span class="add">[+]</span> 启动时自动弹出的公告 3 秒后自动收起。</li>
<li><span class="fix">[/]</span> 手动点「公告」打开时不再自动关闭，仍然点面板才收起。</li>
<li><span class="fix">[/]</span> 自动关闭计时在手动打开、点击收起时会取消，避免误关。</li>
</ul>

<h2>v2.1.0 · 批次 78</h2>
<ul>
<li><span class="fix">[/]</span> 修复手动解析把“50,500,200,550”这种坐标当成选项文字补齐的问题。</li>
<li><span class="fix">[/]</span> 只复用实时 OCR 管道的文字；没有真实选项文字时，改用纯文字 OCR 提示重新识别。</li>
<li><span class="fix">[/]</span> 选项正文必须是中文/英文内容，纯数字坐标一律丢弃。</li>
</ul>

<h2>v2.1.0 · 批次 77</h2>
<ul>
<li><span class="fix">[/]</span> 手动解析优先复用实时识题已有的 OCR 文字，选项正文立即补齐，不再一直卡在“正在 OCR 补齐…”。</li>
<li><span class="fix">[/]</span> 没有现成文字时才启动一次视觉 OCR；超过 30 秒自动结束，保留字母和坐标并提示超时。</li>
<li><span class="fix">[/]</span> 实时识题本身的解析和点击逻辑未改动。</li>
</ul>

<h2>v2.1.0 · 批次 76</h2>
<ul>
<li><span class="add">[+]</span> 手动「读取当前界面」在 UI XML 只有 A/B/C/D 标签时，自动截屏 OCR 补齐选项文字。</li>
<li><span class="fix">[/]</span> 补齐后显示完整题干、四个选项正文和点击坐标，不再只有“（选项文字未暴露）”。</li>
<li><span class="fix">[/]</span> 只影响手动读取，实时识题的解析与点击逻辑不变。</li>
</ul>

<h2>v2.1.0 · 批次 75</h2>
<ul>
<li><span class="fix">[/]</span> 修复手动「读取当前界面」只显示 A/B/C/D 标签、却报“0 个选项/未识别到题干”的问题。</li>
<li><span class="fix">[/]</span> UI XML 只有选项字母、没有选项正文时，仍保留 A–D 标签和坐标，能正常显示题干与选项位置。</li>
<li><span class="fix">[/]</span> 选项正文未暴露时显示“（选项文字未暴露）”，不再误判为没有选项。</li>
</ul>

<h2>v2.1.0 · 批次 74</h2>
<ul>
<li><span class="fix">[/]</span> 「当前界面解析」现在会同步显示实时识题的解析：题干、选项、答案和原文。</li>
<li><span class="fix">[/]</span> 只是显示层同步，没有改实时识题的截图、OCR、判断和点击逻辑。</li>
<li><span class="fix">[/]</span> 手动「读取当前界面」仍然可用，会覆盖为 UI XML 解析。</li>
</ul>

<h2>v2.1.0 · 批次 73</h2>
<ul>
<li><span class="add">[+]</span> 本地模型管理加入「一键下载并配置」：先选部署磁盘，再自动下载 qwen2.5vl:7b 与 deepseek-r1:7b。</li>
<li><span class="add">[+]</span> 下载完成后自动把豆包槽位配成 qwen 识屏、DeepSeek 槽位配成 deepseek-r1 判断，接口指向本机 Ollama。</li>
<li><span class="fix">[/]</span> 模型目录固定为「所选磁盘:\\InkToolboxModels\\ollama」，并写入 OLLAMA_MODELS，重启 Ollama 生效。</li>
</ul>

<h2>v2.1.0 · 批次 72</h2>
<ul>
<li><span class="fix">[/]</span> 首页公告新增本地模型正确率后，邮箱行被挤出面板；去掉多余空行，恢复 Bug 反馈邮箱显示。</li>
</ul>

<h2>v2.1.0 · 批次 71</h2>
<ul>
<li><span class="fix">[/]</span> 首页公告补充说明：本地模型受硬件限制，正确率大约在 60%~90% 左右。</li>
</ul>

<h2>v2.1.0 · 批次 70</h2>
<ul>
<li><span class="add">[+]</span> 多选增加“题干范围复核”：第一次答案后再独立判一遍，只保留两次都判为正确的交集。</li>
<li><span class="fix">[/]</span> 针对“正确 ABC、实际 ABCD/ABCE”这类多选多勾一个的问题，用交集排除超范围选项。</li>
<li><span class="fix">[/]</span> 多选提示强调“表述正确但超出题干范围也要标错”，不再只看关键词。</li>
</ul>

<h2>v2.1.0 · 批次 69</h2>
<ul>
<li><span class="fix">[/]</span> “判断模型”现在真正控制文本答题：选豆包就豆包答，选千问就千问答，选 DeepSeek 就 DeepSeek 答。</li>
<li><span class="fix">[/]</span> 状态栏拆成“判断：… / 识屏：…”两行，不再让人误以为判断模型等于识屏模型。</li>
<li><span class="fix">[/]</span> 识屏仍独立选最佳视觉模型（当前 qwen2.5vl），答题模型与识屏模型可以不同。</li>
</ul>

<h2>v2.1.0 · 批次 68</h2>
<ul>
<li><span class="fix">[/]</span> 按你的要求回退到批次 64 的判断方式：撤销单选日期专用提示、单选第二次复核、多选第二次交集复核。</li>
<li><span class="fix">[/]</span> 单选恢复为“逐项排除 + radio 点击”；多选恢复逐项判定 + 缺失/多余修正；判断恢复 A/B + 三次裁决。</li>
<li><span class="fix">[/]</span> 保留后台继续识题和支持面板延迟渲染，这两项与题型算法无关。</li>
</ul>

<h2>v2.1.0 · 批次 67</h2>
<ul>
<li><span class="add">[+]</span> 单选增加“日期/时间题”专用提示：选项出现多个年月时，先确认事件确切时间，再逐项核对，避免凭相近月份选。</li>
<li><span class="fix">[/]</span> 针对“总体国家安全观于（ ）提出”这类题，模型不再只凭 2014 年的印象选 1 月。</li>
<li><span class="fix">[/]</span> 只改单选题策略，多选和判断未动。</li>
</ul>

<h2>v2.1.0 · 批次 66</h2>
<ul>
<li><span class="add">[+]</span> 单选题增加第二次独立复核：逐项排除后再独立做一次，两次答案一致才点击。</li>
<li><span class="fix">[/]</span> 两次不一致时不点击，避免单选第一次选错直接生效；多选和判断不受影响。</li>
<li><span class="fix">[/]</span> 复核失败或画面切换同样不点击，保留手动判断空间。</li>
</ul>

<h2>v2.1.0 · 批次 65</h2>
<ul>
<li><span class="add">[+]</span> 实时识题切到后台/切页后不再自动关闭，只有点「停止实时识题」或退出程序才停。</li>
<li><span class="fix">[/]</span> 修复 `hideEvent` 里无条件调用 `stop_watch()` 导致页面一隐藏就停的问题。</li>
<li><span class="fix">[/]</span> 后台继续监听时仍按原逻辑截图、作答和翻页。</li>
</ul>

<h2>v2.1.0 · 批次 64</h2>
<ul>
<li><span class="add">[+]</span> 单选题统一改为逐项排除：每个选项先判“匹配/不匹配”，再取唯一匹配项，减少凭关键词直选。</li>
<li><span class="fix">[/]</span> 支持页的使用说明/更新公告改为先弹出玻璃面板、再延迟渲染长文本，打开时不再卡一下。</li>
<li><span class="fix">[/]</span> 多选与判断的提示词、点击和裁决逻辑未改动。</li>
</ul>

<h2>v2.1.0 · 批次 63</h2>
<ul>
<li><span class="add">[+]</span> 三套题型各自调提示词：单选先排除再选唯一；多选逐项独立、不凑数；判断按整句并注意绝对化词。</li>
<li><span class="fix">[/]</span> 提示词统一收口到策略模块，`quiz_page` 不再维护一份重复副本，避免改一套漏一套。</li>
<li><span class="fix">[/]</span> 判断题提示明确只输出 A/B，减少格式漂移。</li>
</ul>

<h2>v2.1.0 · 批次 62</h2>
<ul>
<li><span class="add">[+]</span> 单选增加“角色词匹配”：识别“以（ ）为宗旨/根本/基础/保障/依托”，要求模型逐项判断匹配项，不能把“保障”当“依托”。</li>
<li><span class="add">[+]</span> 答案解析优先采用逐项“匹配/不匹配”，唯一匹配项作为答案，减少凭关键词直选。</li>
<li><span class="fix">[/]</span> 修掉“总体国家安全观五大要素中，以（ ）为依托”这类题选错的问题。</li>
</ul>

<h2>v2.1.0 · 批次 61</h2>
<ul>
<li><span class="fix">[/]</span> 修复模型只回裸字母 B（没有“答案：”前缀）时被误判为“没有找到答案字母”。</li>
<li><span class="add">[+]</span> 答案解析新增“单独一行 A–H”兜底，兼容本地模型省略前缀的输出。</li>
<li><span class="fix">[/]</span> 不再因为格式少一个“答案：”就整题不点。</li>
</ul>

<h2>v2.1.0 · 批次 60</h2>
<ul>
<li><span class="add">[+]</span> XML 行中心与截图选项行做偏移校验：差超过约 70–84px 就回退截图圆圈，避免 XML 坐标偏到相邻行。</li>
<li><span class="fix">[/]</span> 初次点击和二次审查补点共用同一套偏移校验。</li>
<li><span class="fix">[/]</span> 回退时会写日志，能看出这次用的是 XML 点还是截图点。</li>
</ul>

<h2>v2.1.0 · 批次 59</h2>
<ul>
<li><span class="fix">[/]</span> 自检发现：UIAutomator 的 options 解析为空时，XML 其实仍有“选项A”节点；现在从原始节点补出 A–H 的行中心坐标。</li>
<li><span class="fix">[/]</span> 这样即使选项解析失败，补点也不会退回可能偏移的蓝色圆圈扫描。</li>
<li><span class="fix">[/]</span> 补齐 XML 坐标来源日志，点击失败时能看出是 XML 点还是截图行点。</li>
</ul>

<h2>v2.1.0 · 批次 58</h2>
<ul>
<li><span class="fix">[/]</span> 点击坐标优先用 UI XML 的“可点击行中心”，不再优先用蓝色圆圈扫描；选项一移动就不会点错行。</li>
<li><span class="fix">[/]</span> 补点 A/C 时也优先用 XML 行中心，避免补点又打到相邻选项。</li>
<li><span class="fix">[/]</span> 修复“期望 A、B，实际 B”——A 的圆形坐标偏到 B 附近的情况。</li>
</ul>

<h2>v2.1.0 · 批次 57</h2>
<ul>
<li><span class="add">[+]</span> 三种题型拆成独立策略包：单选、多选、判断各自维护提示词、答案解析、校验和点击计划。</li>
<li><span class="add">[+]</span> 三套策略只共享 `QuizSnapshot` 数据，不共享判断/点击逻辑；题型通过注册表选择。</li>
<li><span class="add">[+]</span> 单选/判断的互斥点击、多选的缺失/多余项修正分别放在各自策略里，改一套不会碰另外两套。</li>
</ul>

<h2>v2.1.0 · 批次 56</h2>
<ul>
<li><span class="fix">[/]</span> 修复判断题点击：判断题和单选一样是互斥选项，旧逻辑先点答案再点旧选项，会把答案又取消。</li>
<li><span class="fix">[/]</span> 单选和判断统一走 radio 语义：答案未选只点答案；答案已选才清多余项。</li>
<li><span class="fix">[/]</span> 多选仍走多选逻辑，三套算法互不混用。</li>
<li><span class="fix">[/]</span> 修正点击前清空 XML 缓存，避免补点 C 后仍拿旧 A、B 状态重审。</li>
</ul>

<h2>v2.1.0 · 批次 55</h2>
<ul>
<li><span class="fix">[/]</span> 多选审查漏项（期望 ABC、实际 AB）允许再修正一次，最多补点两轮。</li>
<li><span class="fix">[/]</span> 修正后等待从 1.1 秒延长到 1.6 秒，避免 WebView 还没渲染完就重审。</li>
<li><span class="add">[+]</span> 每次修正都重新读当前选项行，按最新位置点 C，不用旧坐标。</li>
</ul>

<h2>v2.1.0 · 批次 54</h2>
<ul>
<li><span class="add">[+]</span> XML 能直接读到题干和选项时，跳过 OCR，直接交给文本模型；每题省约 3 秒。</li>
<li><span class="add">[+]</span> 同一张截图的 XML 解析结果缓存，重复题型/点击/审查不再反复 dump。</li>
<li><span class="fix">[/]</span> 点击后主动失效 XML 缓存，避免拿点击前的旧“已选择”状态审查。</li>
</ul>

<h2>v2.1.0 · 批次 53</h2>
<ul>
<li><span class="add">[+]</span> 严格三选一：题型未确认时不再套通用算法自动点击，提示用户手动选择题型。</li>
<li><span class="add">[+]</span> OCR 失败转视觉兜底时也带题型提示：单选只给一个、多选给全部、判断只给 A/B。</li>
<li><span class="fix">[/]</span> 三种题型全程走各自策略；未知题型不猜、不点。</li>
</ul>

<h2>v2.1.0 · 批次 52</h2>
<ul>
<li><span class="fix">[/]</span> 单选题按单选/radio 语义点击：预选 B、答案 A 时只点 A，不再点完 A 又点 B 把 A 取消。</li>
<li><span class="fix">[/]</span> 只有答案已选中且存在多余项时，才取消多余项；不再把“补缺失 + 取消额外”的通用多选逻辑套到单选。</li>
<li><span class="add">[+]</span> 点击日志保留实际点击项，单选不再出现一次点击 A、B 两条的误操作。</li>
</ul>

<h2>v2.1.0 · 批次 51</h2>
<ul>
<li><span class="fix">[/]</span> 修复 XML 的“已选择”列表为空时被当成权威空状态：已选中的 B 会被再点一次，结果反而取消。</li>
<li><span class="fix">[/]</span> XML 没有“已选择”标记时改用像素判断，不再盲目清空已选状态。</li>
<li><span class="fix">[/]</span> 单题点击前已选对 B 时直接跳过点击，不再点掉；二次审查也不会因为 XML 空而误报“实际无”。</li>
</ul>

<h2>v2.1.0 · 批次 49</h2>
<ul>
<li><span class="add">[+]</span> 多选改为逐项判定：每个选项单独判“正确/错误”，答案由所有“正确”项汇总。</li>
<li><span class="add">[+]</span> 逐项结果优先于模型最后那行答案；两者不一致时记录日志并按逐项结果点击。</li>
<li><span class="fix">[/]</span> 支持 A–H 多选项，逐项提示各带一句理由，减少漏选和凭关键词乱选。</li>
</ul>

<h2>v2.1.0 · 批次 48</h2>
<ul>
<li><span class="fix">[/]</span> 修复判断题第三次只返回“B/错误/我认为是 B”时被误判为“没有 A/B”的问题。</li>
<li><span class="add">[+]</span> 判断题解析支持裸字母、答案行、判断/是/选择等说法，再取 A/B。</li>
<li><span class="fix">[/]</span> 第三次裁决能正常进入三次多数投票，不再因格式问题卡住。</li>
</ul>

<h2>v2.1.0 · 批次 47</h2>
<ul>
<li><span class="add">[+]</span> 判断题两次 A/B 不一致时，自动做第三次独立裁决，按三次多数决定。</li>
<li><span class="add">[+]</span> 判断题复核改用专用提示，只允许 A（正确）/B（错误），不掺入单选多选格式。</li>
<li><span class="fix">[/]</span> 第三次仍没有 A/B 或画面切换时不点击，避免掷硬币式乱点。</li>
</ul>

<h2>v2.1.0 · 批次 46</h2>
<ul>
<li><span class="add">[+]</span> 题型识别统一成一套：手动指定 &gt; XML &gt; OCR &gt; 选项数量，并在日志里记录来源。</li>
<li><span class="add">[+]</span> 单选、多选、判断抽成三套策略：各自的提示词、答案形状校验、重问规则。</li>
<li><span class="add">[+]</span> 新增「题型」下拉：自动识别 / 单选 / 多选 / 判断；自动识别不准时可以手动锁定。</li>
</ul>

<h2>v2.1.0 · 批次 45</h2>
<ul>
<li><span class="fix">[/]</span> 修复判断题模型答“对/错/正确/错误/√/×”时解析不到答案的问题，自动映射为 A/B。</li>
<li><span class="fix">[/]</span> 判断题只允许 A/B；其它字母拒绝点击。</li>
<li><span class="fix">[/]</span> OCR 失败转视觉兜底后，不再被后台 OCR 重试覆盖状态或来回循环。</li>
</ul>

<h2>v2.1.0 · 批次 44</h2>
<ul>
<li><span class="add">[+]</span> 优先从 UIAutomator 原始 XML 直接提取题干和选项文字，完全绕过 OCR；OCR 只做兜底。</li>
<li><span class="add">[+]</span> XML 文本会去掉“已选择”后缀、保留真实选项文字，再交给本地文本模型作答。</li>
<li><span class="fix">[/]</span> 选项文字不再依赖视觉模型，彻底避免把 A–E 读成 50,500 坐标串。</li>
</ul>

<h2>v2.1.0 · 批次 43</h2>
<ul>
<li><span class="add">[+]</span> OCR 质量检查：如果转写结果只有坐标/数字、没有选项文字，自动换纯文字提示重转一次。</li>
<li><span class="add">[+]</span> 两轮 OCR 都没有选项文字时，自动退回视觉模型直接作答，不再卡在“文本模型没有答案”。</li>
<li><span class="fix">[/]</span> 专门针对截图里 A–E 被读成 50,500 这类坐标串的情况。</li>
</ul>

<h2>v2.1.0 · 批次 42</h2>
<ul>
<li><span class="add">[+]</span> OCR 改成纯文字转写，不再让模型同时输出坐标；避免把 A–E 选项读成一串 50,500 之类的数字。</li>
<li><span class="add">[+]</span> 每种题型单独作答：单选只要一个、多选要全部、判断只允许 A/B，各有独立重问。</li>
<li><span class="fix">[/]</span> 点击坐标改由截图行定位，和 OCR 文字彻底分开，不再依赖模型给坐标。</li>
</ul>

<h2>v2.1.0 · 批次 41</h2>
<ul>
<li><span class="add">[+]</span> 多选题只识别出一个字母时，自动按「必须给全部正确项」重问一次，避免漏选。</li>
<li><span class="fix">[/]</span> 重问仍只有一个字母时拒绝点击，不再把多选当单选做。</li>
<li><span class="add">[+]</span> 多选题重问提示要求逐项判断 A–H，输出完整字母组合。</li>
</ul>

<h2>v2.1.0 · 批次 40</h2>
<ul>
<li><span class="fix">[/]</span> 修复 UIAutomator 选项解析偶发为空时，题型和“已选择”状态一起失效的问题；现在会直接扫原始 XML。</li>
<li><span class="fix">[/]</span> 单选题即使 OCR 漏题型、R1 返回 A、C，也会被识别为单选并重新问一次，只允许一个字母。</li>
<li><span class="fix">[/]</span> 单选题重问仍返回多个字母时拒绝点击，不再把单选做成 A、B、C。</li>
</ul>

<h2>v2.1.0 · 批次 39</h2>
<ul>
<li><span class="fix">[/]</span> 修复本地 OCR 流程偶发“文本模型没有给出答案字母”：第一次没解析到答案时，自动用短提示再问一次。</li>
<li><span class="add">[+]</span> 短提示只要求一个字母，避免 DeepSeek-R1 把 token 全花在推理过程上。</li>
<li><span class="fix">[/]</span> 短提示仍失败时保持不点击，不会硬猜。</li>
</ul>

<h2>v2.1.0 · 批次 38</h2>
<ul>
<li><span class="add">[+]</span> 二次审查增加 UIAutomator XML 的“已选择”状态；XML 可用时优先用真实节点判断，不再被蓝色字母/描边误判成多选。</li>
<li><span class="add">[+]</span> 点击前也读 XML 的已选状态，已选 B 不会因为截图误判而被漏掉；单选/多选题型以 XML 的“单选题/多选题”为准。</li>
<li><span class="fix">[/]</span> 修复单选题因 OCR 漏题型、R1 返回 A、C 时被当成多选点击的问题。</li>
</ul>

<h2>v2.1.0 · 批次 37</h2>
<ul>
<li><span class="fix">[/]</span> 修复本地 OCR 流程里 DeepSeek-R1 没按“答案：X”格式输出、被误判为“没有答案字母”的问题。</li>
<li><span class="fix">[/]</span> 文本模型没给出答案时，会回退读取 OCR 结果里的答案行，或最后一行单独字母。</li>
<li><span class="fix">[/]</span> 送给文本模型的 OCR 文本会先去掉可能误带的“答案：”行，避免先入为主。</li>
</ul>

<h2>v2.1.0 · 批次 36</h2>
<ul>
<li><span class="add">[+]</span> 新增「本地 OCR + 文本模型作答」：qwen 只转写题干/选项，DeepSeek-R1 负责推理作答，不花云端额度。</li>
<li><span class="add">[+]</span> 默认开启；不想用可在实时识题里取消勾选，仍走原来的视觉模型直接作答。</li>
<li><span class="fix">[/]</span> 修复 Ollama DeepSeek-R1 只返回 reasoning、内容为空时报错的问题。</li>
</ul>

<h2>v2.1.0 · 批次 35</h2>
<ul>
<li><span class="add">[+]</span> 多选题支持 2–8 个选项（A–H），不再只限 A–D；6 选项题也能逐项点击。</li>
<li><span class="add">[+]</span> 识题与坐标提示扩展到 A–H，选项行检测按实际数量选 6 行。</li>
<li><span class="fix">[/]</span> 修复多选题选项一多就判“未找到选项行”而不点击的问题。</li>
</ul>

<h2>v2.1.0 · 批次 34</h2>
<ul>
<li><span class="fix">[/]</span> 修复「第一次单选题答案 B 正确，复核却重复输出多个字母导致不点击」。</li>
<li><span class="fix">[/]</span> 单选题：第一次是单个答案、复核却返回多个时，采用第一次的单选答案，不再被复核的格式错误否掉。</li>
<li><span class="fix">[/]</span> 单选题复核提示明确禁止输出选项列表、坐标和解析，只允许答案一行。</li>
</ul>

<h2>v2.1.0 · 批次 33</h2>
<ul>
<li><span class="fix">[/]</span> 修复单选题被模型答成多个字母：单选题第一次返回多字母时，自动切换「只能选一个」的专项重判。</li>
<li><span class="add">[+]</span> 二次审查不一致时，不再只补漏选项，也会取消多选/误选的多余选项，然后重审一次。</li>
<li><span class="fix">[/]</span> 单选题最终答案仍多于一个时拒绝点击，避免把单选题做成多选。</li>
</ul>

<h2>v2.1.0 · 批次 32</h2>
<ul>
<li><span class="add">[+]</span> 自动作答增加答案二次独立复核：第一次识题后，再让视觉模型独立重做一次。</li>
<li><span class="fix">[/]</span> 两次答案不一致或复核失败时不自动点击，优先保证正确率。</li>
<li><span class="add">[+]</span> 识题提示要求逐项判断选项、多选题逐项核对，并返回置信度。</li>
</ul>

<h2>v2.1.0 · 批次 31</h2>
<ul>
<li><span class="add">[+]</span> 新增旧结果保护：AI 返回时如果画面已经切到成绩/报告页，直接丢弃旧题结果，不再自动点击。</li>
<li><span class="add">[+]</span> 新增答题页保护：当前截图找不到 A–D 选项行时，禁止自动点击，避免在成绩页胡点。</li>
<li><span class="fix">[/]</span> 识题页状态栏改为显示真正参与识屏的视觉模型（例如豆包 · qwen2.5vl），不再只显示文本 DeepSeek。</li>
</ul>

<h2>v2.1.0 · 批次 30</h2>
<ul>
<li><span class="fix">[/]</span> 修复「ABCD 全部选中时，实心圆检测返回空」：四个填充项的蓝色分数都高，旧逻辑误以为没有差异。</li>
<li><span class="fix">[/]</span> 实心圆检测改为绝对阈值 + 相对峰值判断，全选四项也能识别。</li>
<li><span class="fix">[/]</span> 自动作答日志现在只写实际点击的选项，跳过已选项时不再显示「点击 A、B、C、D」。</li>
</ul>

<h2>v2.1.0 · 批次 29</h2>
<ul>
<li><span class="fix">[/]</span> 修复「点击前 A/B 已经选中，自动作答又点 A/B 把它们取消」的问题。</li>
<li><span class="add">[+]</span> 点击前先读取当前已选状态，只点缺失选项；已满足答案时直接跳过点击。</li>
<li><span class="add">[+]</span> 当前选错的额外选项会被单独取消；已选正确项不再重复点。</li>
<li><span class="fix">[/]</span> 二次审查允许「实心圆已全选 + 前后差异只包含新增项」，避免视觉模型把 A/B 误读成当前状态。</li>
</ul>

<h2>v2.1.0 · 批次 28</h2>
<ul>
<li><span class="add">[+]</span> 多选点击前增加 UIAutomator XML 坐标校正，优先使用界面节点的真实中心，截图行坐标作为回退。</li>
<li><span class="add">[+]</span> 调试模式现在会同时保存审查前后的截图到桌面 `ShuiMoNT——debug` 文件夹，便于定位漏选。</li>
<li><span class="fix">[/]</span> 继续每点一个选项前重新截屏定位，处理选项区域撑开。</li>
</ul>

<h2>v2.1.0 · 批次 27</h2>
<ul>
<li><span class="fix">[/]</span> 重新构建多选点击流程：每点一个选项前都重新截屏、重新定位 A–D 行，避免选中 A/B 后页面撑开导致 C/D 坐标失效。</li>
<li><span class="fix">[/]</span> 二次审查检测到选项行位置移动时，自动跳过前后位置比较，改用实心圆 + AI，避免拿旧坐标误判。</li>
<li><span class="fix">[/]</span> 针对「ABCD 已选但审查漏 C/D」，不再一次算完四个坐标就连续点。</li>
</ul>

<h2>v2.1.0 · 批次 26</h2>
<ul>
<li><span class="fix">[/]</span> 修复「实际已勾选 ABCD，但二次审查误判 C 漏选」。</li>
<li><span class="add">[+]</span> 新增整行变化检测：扫描选项整行（含圆圈、背景、勾选样式），不再只看圆圈附近一小块。</li>
<li><span class="fix">[/]</span> C 选项的选中样式只要与点击前不同，就会被识别；另两路像素即使漏 C，也不会再把它判成漏选。</li>
</ul>

<h2>v2.1.0 · 批次 25</h2>
<ul>
<li><span class="fix">[/]</span> 多选答题改为点击选项最左侧圆形选择标记的中心，不再点选项文字中间。</li>
<li><span class="fix">[/]</span> 补点漏选项时同样重新定位圆形标记，修复 C 选项反复补点仍不生效。</li>
<li><span class="fix">[/]</span> 解决部分答题 WebView 只有圆圈区域可点、文字区域不响应的问题。</li>
</ul>

<h2>v2.1.0 · 批次 24</h2>
<ul>
<li><span class="add">[+]</span> 侧栏底部新增「调试模式」复选框。</li>
<li><span class="add">[+]</span> 启用后在桌面生成 `ShuiMoNT——时间.log`，记录运行、设备、AI、识题、审查日志。</li>
<li><span class="add">[+]</span> 日志自动脱敏 sk- / Bearer 凭据，关闭开关即停止写入。</li>
<li><span class="fix">[/]</span> 调试开关状态会持久化，下次启动自动恢复。</li>
</ul>

<h2>v2.1.0 · 批次 23</h2>
<ul>
<li><span class="add">[+]</span> 二次审查发现漏选时自动补点缺失选项一次，再重新完整审查。</li>
<li><span class="add">[+]</span> 视觉模型明确看到完整答案、而像素只漏检部分选项时，允许 AI 补足像素漏检。</li>
<li><span class="fix">[/]</span> 多选点击间隔从 0.25 秒放宽到 0.4 秒，降低 ABCD 中某一项未注册的概率。</li>
<li><span class="fix">[/]</span> 补点只针对「实际是期望的真子集」，有额外选项或结论冲突时不会乱补。</li>
</ul>

<h2>v2.1.0 · 批次 22</h2>
<ul>
<li><span class="add">[+]</span> 二次审查新增「使用多模型」开关，可勾选任意数量的视觉模型。</li>
<li><span class="add">[+]</span> 「选择模型」改为毛玻璃勾选列表，✓/○ 标记选中状态，不限数量。</li>
<li><span class="add">[+]</span> 多个模型并发复核，按多数与像素证据共同判断；相同 Base URL + 模型自动去重。</li>
<li><span class="fix">[/]</span> 多模型列表只列真正支持图片的视觉模型，纯文本模型不再出现。</li>
</ul>

<h2>v2.1.0 · 批次 21</h2>
<ul>
<li><span class="add">[+]</span> 二次审查重做为「实心圆检测 + 点击前后差异 + AI 交叉复核」三路确认。</li>
<li><span class="fix">[/]</span> 不再由单一路像素差异直接判定；两路像素一致才快速通过，不一致必须 AI 与像素交叉确认。</li>
<li><span class="fix">[/]</span> 点击后等待从 1.1 秒延长到 1.35 秒，给最后一个选项的选中动画留出时间。</li>
<li><span class="fix">[/]</span> AI 复核提示明确只看最左侧圆形标记，忽略文字颜色、解析和计时器。</li>
</ul>

<h2>v2.1.0 · 批次 20</h2>
<ul>
<li><span class="add">[+]</span> 新增「千问」判断模型，识题页与屏幕识别都可切换。</li>
<li><span class="add">[+]</span> 千问默认连接本机 Ollama 的 qwen2.5vl:7b，也可改成 DashScope 兼容地址。</li>
<li><span class="add">[+]</span> API 设置与识题页新增「选模型」，用液态玻璃列表选择本机/云端模型。</li>
<li><span class="fix">[/]</span> 自动获取模型时不再把 qwen2.5vl 覆盖成 deepseek-r1；本机模型的视觉标记会随模型同步。</li>
</ul>

<h2>v2.1.0 · 批次 19</h2>
<ul>
<li><span class="add">[+]</span> 实时识题会自动回退到本机已安装的视觉模型（优先 qwen2.5vl:7b），不再卡在文本模型。</li>
<li><span class="fix">[/]</span> 修复历史配置把「豆包 / DeepSeek」两个本机项都写成 deepseek-r1:7b 的问题；本机视觉标记改为按真实模型名判断。</li>
<li><span class="fix">[/]</span> 已自动修正当前机器上的 AI 配置为本地 qwen2.5vl:7b。</li>
</ul>

<h2>v2.1.0 · 批次 18</h2>
<ul>
<li><span class="add">[+]</span> 本机模型列表标注「视觉 / 文本」，并优先排列视觉模型。</li>
<li><span class="fix">[/]</span> 修复 Ollama 的 `qwen2.5vl:7b` 因缺少连字符未被识别为视觉模型。</li>
<li><span class="fix">[/]</span> 纯文本模型误收图片时，不再直接抛 500 原文，改为提示改用 qwen2.5vl / 豆包视觉。</li>
<li><span class="fix">[/]</span> 实时识题缺视觉模型时，提示具体可选模型，不再只说「没有可用的视觉模型」。</li>
</ul>

<h2>v2.1.0 · 批次 17</h2>
<ul>
<li><span class="add">[+]</span> 公告、支持页详情、实时识屏的展开与收起增加透明度过渡，不再硬切内容。</li>
<li><span class="fix">[/]</span> 支持页详情改为 420ms OutQuint + 240ms 淡入淡出，关闭时先淡出再缩回按钮。</li>
<li><span class="fix">[/]</span> 实时识屏内容改为随面板渐显/渐隐，胶囊标题同步交叉淡入淡出。</li>
<li><span class="fix">[/]</span> 公告胶囊标题与面板正文改为交叉淡入，避免文字突然跳变。</li>
</ul>

<h2>v2.1.0 · 批次 16</h2>
<ul>
<li><span class="add">[+]</span> 启动圆形 Logo 下方新增「ShuiMoNT」字样。</li>
<li><span class="add">[+]</span> Logo 下方新增题句「醉后不知天上水，满船清梦压星河」。</li>
</ul>

<h2>v2.1.0 · 批次 15</h2>
<ul>
<li><span class="add">[+]</span> 启动字标结束后新增深色圆形 Logo 过场：Logo 轻轻呼吸一次（600ms）。</li>
<li><span class="add">[+]</span> Logo 放大成圆形门，遮罩从中心向全屏展开（700ms，先慢后快），首页从圆里露出来。</li>
<li><span class="add">[+]</span> 首页卡片从下往上依次浮起，每块间隔 60ms，带淡入。</li>
<li><span class="fix">[/]</span> 字标到首页之间用淡入过渡，不再白屏或硬切。</li>
</ul>

<h2>v2.1.0 · 批次 14</h2>
<ul>
<li><span class="del">[-]</span> 回退侧栏导航的磨砂玻璃底和悬浮阴影。</li>
<li><span class="fix">[/]</span> 保留悬停径向光斑、光标附近边框提亮和 3D 倾斜。</li>
<li><span class="fix">[/]</span> 未选中导航恢复透明，仅选中项保留原来的浅蓝渐变。</li>
</ul>

<h2>v2.1.0 · 批次 13</h2>
<ul>
<li><span class="add">[+]</span> 左侧导航改为磨砂玻璃卡片。</li>
<li><span class="add">[+]</span> 悬停时光斑跟随鼠标，卡片边框在光标附近局部提亮。</li>
<li><span class="add">[+]</span> 卡片随光标轻微 3D 倾斜（最大 3.2°），移出平滑复原。</li>
<li><span class="fix">[/]</span> 导航悬停不再是整块纯色背景。</li>
</ul>

<h2>v2.1.0 · 批次 12</h2>
<ul>
<li><span class="add">[+]</span> 「使用说明 / 更新公告 / 创作名单 / 关于」改为从侧栏按钮原位放大成详情视图。</li>
<li><span class="add">[+]</span> 关闭详情时沿原路径收回到按钮，按钮重新出现。</li>
<li><span class="fix">[/]</span> 支持页详情不再是单独居中的系统弹窗。</li>
</ul>

<h2>v2.1.0 · 批次 11</h2>
<ul>
<li><span class="add">[+]</span> 新增「创作名单」模块。</li>
<li><span class="add">[+]</span> 创作名单使用可悬停浮起的玻璃卡片：鼠标移入时卡片轻轻上浮 6px，移出回落。</li>
<li><span class="add">[+]</span> 名单：QQ 3301873699；DeepSeek-V4.1-Flash。</li>
</ul>

<h2>v2.1.0 · 批次 10</h2>
<ul>
<li><span class="add">[+]</span> 更新公告改为固定维护项：以后每次新增、移除或修复都会同步写入本页。</li>
</ul>

<h2>v2.1.0 · 批次 9</h2>
<ul>
<li><span class="add">[+]</span> 新增「更新公告」入口和本版本日志。</li>
<li><span class="add">[+]</span> API 本机模型选择改为毛玻璃列表。</li>
<li><span class="add">[+]</span> 点击延迟支持「固定 / 范围」两种模式，范围模式每次随机取值。</li>
<li><span class="fix">[/]</span> 模式选择不再使用原生 QComboBox，改为自绘毛玻璃浮层。</li>
<li><span class="fix">[/]</span> 确认框 Yes/No 深灰按钮改为渐变蓝液态玻璃。</li>
</ul>

<h2>v2.1.0 · 批次 8</h2>
<ul>
<li><span class="add">[+]</span> 新增一键配置本地模型：选择目录后自动重启 Ollama、设置模型路径并拉取 qwen2.5vl:7b。</li>
<li><span class="add">[+]</span> 已检测到模型时提示「你已配置完毕本地模型，是否覆盖？」；选是覆盖安装，选否取消。</li>
<li><span class="add">[+]</span> 一键配置按钮不再依赖“模型为空”，始终显示。</li>
<li><span class="fix">[/]</span> 一键配置支持服务停止、已有模型和缺模型补装。</li>
</ul>

<h2>v2.1.0 · 批次 7</h2>
<ul>
<li><span class="add">[+]</span> 新增公告胶囊：点击从胶囊流体展开为毛玻璃面板。</li>
<li><span class="add">[+]</span> 进入程序自动弹出公告，内容包含反馈邮箱 3301873699@qq.com。</li>
<li><span class="add">[+]</span> 新增作者信息、Powered by DeepSeek。</li>
<li><span class="add">[+]</span> 新增 ShuiMoNT 品牌 Logo（白发红眼少女），同步 exe、窗口、任务栏和侧栏。</li>
<li><span class="del">[-]</span> 移除旧「水墨工具箱」品牌和旧 exe 文件名。</li>
</ul>

<h2>v2.1.0 · 批次 6</h2>
<ul>
<li><span class="add">[+]</span> 自动作答支持 2 选项判断题和多选题，多选答案可连写 AB / ACD。</li>
<li><span class="add">[+]</span> 新增点击后二次审查：比较点击前后选中圈，通过后才允许翻页。</li>
<li><span class="add">[+]</span> 新增自动翻页：左滑或点「下一题」按钮，可单独选择。</li>
<li><span class="add">[+]</span> 新增可调点击延迟。</li>
<li><span class="add">[+]</span> AI 作答与解析显示在实时识题卡片。</li>
<li><span class="fix">[/]</span> 修复答案 A 实际点到 C。</li>
<li><span class="fix">[/]</span> 修复多选题只点 A、判断题不点、换题后预览不刷新。</li>
<li><span class="fix">[/]</span> 修复「下一题」在判断题布局下失效。</li>
<li><span class="del">[-]</span> 移除只靠单个 BOX 猜坐标的自动点击路径。</li>
</ul>

<h2>v2.1.0 · 批次 5</h2>
<ul>
<li><span class="add">[+]</span> 实时识题：屏幕变化检测 + 实时截图，只保留 current_question.png。</li>
<li><span class="add">[+]</span> 本地模型管理页：启停 Ollama、模型列表、加载/卸载、打开目录。</li>
<li><span class="add">[+]</span> 本地模型部署到 D 盘，OLLAMA_MODELS 指向 D:\\Working\\Ollama\\models。</li>
<li><span class="add">[+]</span> 新增 ShuiMoNT 启动字标：S 先落位，huiMoNT 从底部升起，结束后停留 1 秒。</li>
<li><span class="add">[+]</span> 关闭主窗口后由独立清理进程显示毛玻璃进度条，清理内部截图、识题图、历史和日志。</li>
<li><span class="fix">[/]</span> 修复 1080×2392 截图超出 4096 上下文导致 HTTP 400。</li>
<li><span class="del">[-]</span> 移除识题时保留多张历史截图的做法。</li>
</ul>

<h2>v2.1.0 · 批次 4</h2>
<ul>
<li><span class="add">[+]</span> 手机答题新增 UIAutomator XML 解析、题目/选项坐标和确认点击。</li>
<li><span class="add">[+]</span> 新增实时识题卡片。</li>
<li><span class="add">[+]</span> 新增识别后自动点击答案（实验）。</li>
<li><span class="fix">[/]</span> 修复 dump 前旧 XML 残留，避免读成上一次桌面。</li>
<li><span class="fix">[/]</span> 支持「圆圈 A + 同一行答案文字」的拆分节点。</li>
<li><span class="fix">[/]</span> 计时器持续动画时 uiautomator 仍可能报 could not get idle state，改用截图识题绕过。</li>
</ul>

<h2>v2.1.0 · 批次 3</h2>
<ul>
<li><span class="add">[+]</span> AI 识别合并为一个入口：手机答题 + 屏幕识别两个标签页。</li>
<li><span class="add">[+]</span> 屏幕识别新增实时识屏胶囊，结果流入面板。</li>
<li><span class="add">[+]</span> 自动扫描本机 DeepSeek / 豆包环境变量、HKCU、配置文件和本地 OpenAI 兼容服务。</li>
<li><span class="add">[+]</span> 自动选择视觉/文本模型，支持粘贴 Key、登录控制台、本机模型导入。</li>
<li><span class="fix">[/]</span> 修复自动检测按钮点击偏移和 QGraphicsEffect 导致的命中错位。</li>
<li><span class="fix">[/]</span> 修复无 Key 时不能自动配置调用模型的问题。</li>
</ul>

<h2>v2.1.0 · 批次 2</h2>
<ul>
<li><span class="add">[+]</span> 新增 DeepSeek / 豆包 AI 识屏，豆包视觉 + DeepSeek 文本两段式分析。</li>
<li><span class="add">[+]</span> 识屏结果、检索关键词、Bing 搜索和本地历史。</li>
<li><span class="add">[+]</span> API 设置：Base URL、Key、模型、自动获取、本机服务。</li>
<li><span class="fix">[/]</span> API Key 只存本机 QSettings，不写运行日志。</li>
<li><span class="del">[-]</span> 移除父容器上的 QGraphicsDropShadowEffect / OpacityEffect，修复子控件点击偏移。</li>
</ul>

<h2>v2.1.0 · 批次 1</h2>
<ul>
<li><span class="add">[+]</span> 侧栏「工作区」只保留投屏工作台，「智能」分组加入 AI 识别。</li>
<li><span class="add">[+]</span> AI 识别页使用玻璃 ProviderCard 自选模型。</li>
<li><span class="add">[+]</span> 识屏截图、历史检索和关键词提取。</li>
<li><span class="fix">[/]</span> 修正 DeepSeek 模式与采样器点击混淆。</li>
</ul>

<h2>v2.0.0 · 界面 2.0</h2>
<ul>
<li><span class="add">[+]</span> 改名「水墨工具箱」，整体 UI 重写：渐变蓝、留白、12 栏栅格、液态玻璃卡片。</li>
<li><span class="add">[+]</span> 骨架屏、空状态、悬浮微交互、分段器、拨动开关。</li>
<li><span class="add">[+]</span> 设备卡、日志卡、虚拟按键条、标题字段和实时日志。</li>
<li><span class="add">[+]</span> 数据目录统一到 %LOCALAPPDATA%\\InkToolbox。</li>
<li><span class="del">[-]</span> 移除初版紫罗兰主题和旧版布局。</li>
</ul>

<h2>v1.0.0 · 初版</h2>
<ul>
<li><span class="add">[+]</span> Windows USB 投屏：scrcpy 3.3.3 + 自带 adb 36，单文件 exe。</li>
<li><span class="add">[+]</span> 手机画面独立窗口，鼠标左键点按、右键返回、中键主页，键盘直接输入。</li>
<li><span class="add">[+]</span> 屏幕控制：强制竖屏/横屏/自动旋转/截屏到图片目录。</li>
<li><span class="add">[+]</span> 快捷按键、音量控制、窗口尺寸、清晰度、帧率、剪贴板同步、窗口置顶、全屏、自动投屏。</li>
<li><span class="add">[+]</span> 隐藏 --smoke-test 自检，打包后自动启动、截图、写 JSON。</li>
<li><span class="fix">[/]</span> 修复 scrcpy 与系统 adb 版本冲突，打包时固定使用自带 adb。</li>
</ul>
</body></html>
"""
