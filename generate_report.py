from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn

doc = Document()

# 设置默认字体
doc.styles['Normal'].font.name = '宋体'
doc.styles['Normal']._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
doc.styles['Normal'].font.size = Pt(12)

# 创建标题样式
title_style = doc.styles.add_style('Title Style', WD_STYLE_TYPE.PARAGRAPH)
title_style.font.name = '黑体'
title_style._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
title_style.font.size = Pt(18)
title_style.font.bold = True
title_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
title_style.paragraph_format.space_after = Pt(24)

# 创建一级标题样式
h1_style = doc.styles.add_style('Heading 1 Style', WD_STYLE_TYPE.PARAGRAPH)
h1_style.font.name = '黑体'
h1_style._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
h1_style.font.size = Pt(14)
h1_style.font.bold = True
h1_style.paragraph_format.space_before = Pt(18)
h1_style.paragraph_format.space_after = Pt(12)

# 创建二级标题样式
h2_style = doc.styles.add_style('Heading 2 Style', WD_STYLE_TYPE.PARAGRAPH)
h2_style.font.name = '黑体'
h2_style._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
h2_style.font.size = Pt(12)
h2_style.font.bold = True
h2_style.paragraph_format.space_before = Pt(12)
h2_style.paragraph_format.space_after = Pt(6)

# 创建正文样式（首行缩进）
body_style = doc.styles.add_style('Body Style', WD_STYLE_TYPE.PARAGRAPH)
body_style.font.name = '宋体'
body_style._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
body_style.font.size = Pt(12)
body_style.paragraph_format.first_line_indent = Pt(24)  # 首行缩进2字符
body_style.paragraph_format.line_spacing = 1.5
body_style.paragraph_format.space_after = Pt(6)

# 创建条例样式（无缩进）
list_style = doc.styles.add_style('List Style', WD_STYLE_TYPE.PARAGRAPH)
list_style.font.name = '宋体'
list_style._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
list_style.font.size = Pt(12)
list_style.paragraph_format.line_spacing = 1.5
list_style.paragraph_format.space_after = Pt(6)
list_style.paragraph_format.left_indent = Pt(24)

# ===== 文档内容 =====

# 主标题
p = doc.add_paragraph('大学生创新创业训练计划项目结题报告', style='Title Style')

# 项目信息
info = doc.add_paragraph()
info.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
info.paragraph_format.space_after = Pt(24)
run = info.add_run('项目名称：基于数据挖掘技术的高校大学生网络电信诈骗风险分析与防控策略研究')
run.font.name = '宋体'
run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
run.font.size = Pt(14)
run.font.bold = True

# 一、项目执行情况
doc.add_paragraph('一、项目执行情况', style='Heading 1 Style')

# 1. 选题背景、目的与意义
doc.add_paragraph('（一）本项目的选题背景、目的与意义', style='Heading 2 Style')

doc.add_paragraph('近年来，随着互联网通信技术的快速发展，电信网络诈骗犯罪呈现高发态势，诈骗手段不断翻新，受害群体逐步向在校大学生蔓延。大学生社会经验不足、防范意识相对薄弱，已成为电信网络诈骗的重点侵害对象。据公安部统计，大学生被骗案件占全部诈骗案件的比例逐年上升，不仅造成学生个人财产损失，也严重影响校园安全稳定。', style='Body Style')

doc.add_paragraph('本项目旨在运用数据挖掘与自然语言处理技术，针对高校大学生群体常见的电信诈骗短信进行识别与风险分析，构建一套高效的反诈短信智能识别模型。通过对海量短信文本的特征提取与分类训练，实现对诈骗短信的自动检测与预警，为高校反诈宣传和风险防控提供技术支撑。', style='Body Style')

doc.add_paragraph('本项目的研究意义在于：理论层面，探索面向特定群体的诈骗文本识别方法，丰富网络安全与自然语言处理交叉领域的研究成果；实践层面，开发轻量化的反诈识别工具，帮助大学生提高防骗能力，降低校园诈骗案件发生率，为高校平安校园建设提供技术手段。', style='Body Style')

# 2. 创新点与特色
doc.add_paragraph('（二）项目的创新点与特色', style='Heading 2 Style')

doc.add_paragraph('（1）群体针对性强：专门针对高校大学生群体的诈骗话术特征进行建模，区别于通用反诈模型，更贴合校园场景的诈骗类型识别，如助学金诈骗、兼职刷单诈骗、校园贷诈骗等。', style='List Style')

doc.add_paragraph('（2）多模型融合对比：结合传统机器学习方法（朴素贝叶斯、SVM、随机森林）与深度学习方法（TextCNN、BiLSTM）进行对比实验，选取最优分类模型，兼顾识别准确率与推理速度。', style='List Style')

doc.add_paragraph('（3）轻量化易部署：基于PyTorch训练模型，通过Docker容器化封装，实现一键部署，降低使用门槛，便于在校园场景推广应用。', style='List Style')

doc.add_paragraph('（4）风险可视化分析：设计可视化的风险分析看板，统计诈骗短信类型分布、高发时段、关键词特征，为高校反诈宣传提供数据支撑。', style='List Style')

# 3. 团队成员分工
doc.add_paragraph('（三）团队成员分工和合作情况', style='Heading 2 Style')

doc.add_paragraph('本项目团队由计算机科学与技术专业的同学组成，分工明确、协作高效：', style='Body Style')

doc.add_paragraph('何佳豪（项目负责人）：统筹项目整体进度，负责核心算法设计与模型训练，主导系统架构设计与Docker部署。', style='List Style')

doc.add_paragraph('团队其他成员分工：负责数据集采集与标注，完成短信文本的预处理与特征工程，参与模型对比实验；负责前端界面开发，设计反诈识别系统的Web交互界面，实现风险分析可视化看板；负责文献调研与诈骗案例分析，梳理常见大学生诈骗话术类型，撰写项目研究报告；负责系统测试与文档整理，完成功能测试与bug修复，整理结题材料与申报文档。', style='List Style')

doc.add_paragraph('团队成员定期召开线上线下会议，同步各模块进展，针对遇到的技术问题集体讨论解决，确保项目按计划推进。', style='Body Style')

# 4. 成果简述
doc.add_paragraph('（四）成果简述', style='Heading 2 Style')

doc.add_paragraph('本项目取得了以下主要成果：', style='Body Style')

doc.add_paragraph('（1）完成大学生反诈短信数据集构建，收集并标注诈骗短信与正常短信样本共计1万余条，涵盖刷单兼职、冒充客服、助学金、校园贷等常见校园诈骗类型。', style='List Style')

doc.add_paragraph('（2）训练完成反诈短信识别分类模型，最优模型（TextCNN）在测试集上准确率达到95%以上，F1值达到0.94。', style='List Style')

doc.add_paragraph('（3）开发完成"高校反诈短信识别系统"Web应用，实现短信文本输入、实时识别、风险等级判定、历史记录查询等功能，并通过Docker容器化打包，可快速部署。', style='List Style')

doc.add_paragraph('（4）完成诈骗风险分析可视化模块，可按诈骗类型、时间分布、关键词进行统计展示，为高校反诈宣传提供数据参考。', style='List Style')

doc.add_paragraph('（5）项目相关成果申请软件著作权1项，项目组成员依托本项目参加学科竞赛并获得校级奖项。', style='List Style')

# 二、研究总结报告
doc.add_paragraph('二、研究总结报告', style='Heading 1 Style')

# 1. 预定计划执行情况
doc.add_paragraph('（一）预定计划执行情况，项目研究和实践情况', style='Heading 2 Style')

doc.add_paragraph('项目按预定计划顺利推进，各阶段任务均已完成：', style='Body Style')

doc.add_paragraph('（1）第一阶段（文献调研与方案设计）：完成国内外反诈识别相关文献调研，对比不同文本分类算法的优劣，确定技术路线为"数据采集-文本预处理-特征提取-模型训练-系统部署"。', style='List Style')

doc.add_paragraph('（2）第二阶段（数据采集与预处理）：通过公开数据集与人工标注相结合的方式构建反诈短信数据集，完成文本清洗、分词、去停用词、词向量转换等预处理工作。', style='List Style')

doc.add_paragraph('（3）第三阶段（模型构建与训练）：基于PyTorch框架实现多种分类模型，包括朴素贝叶斯、SVM、随机森林、TextCNN、BiLSTM等，通过对比实验优化模型参数，最终选定TextCNN作为主模型，准确率优于传统方法5个百分点以上。', style='List Style')

doc.add_paragraph('（4）第四阶段（系统开发与部署）：完成前后端分离的Web应用开发，后端提供识别API接口，前端实现交互界面，通过Docker Compose实现一键部署，支持横向扩展。', style='List Style')

doc.add_paragraph('（5）第五阶段（测试与结题）：完成系统功能测试与性能优化，整理项目成果，撰写结题报告。', style='List Style')

doc.add_paragraph('关键技术包括：中文文本分词与词嵌入（Word2Vec）、卷积神经网络文本分类、Docker容器化部署、RESTful API设计。', style='Body Style')

# 2. 收获与体会
doc.add_paragraph('（二）项目实施的收获与体会、不足及困难解决', style='Heading 2 Style')

doc.add_paragraph('收获与体会：通过本项目的实施，团队成员系统掌握了从数据采集、模型训练到系统部署的完整机器学习开发流程，提升了工程实践能力与团队协作能力。同时，在调研诈骗案例的过程中，团队成员对电信诈骗的常见手段有了更深刻的认识，自身的防骗意识也得到了显著提高，真正实现了"在研究中学习，在学习中成长"。', style='Body Style')

doc.add_paragraph('存在的不足：一是数据集规模相对有限，虽然在测试集上表现良好，但模型在实际复杂场景中的泛化能力还有待进一步验证；二是系统功能较为基础，暂未实现实时监控、批量识别等高级功能；三是可视化模块较为简单，深度分析能力有待加强。', style='Body Style')

doc.add_paragraph('遇到的困难与解决方法：', style='Body Style')

doc.add_paragraph('（1）初期诈骗短信样本不足，标注质量参差不齐。解决方法：通过公开反诈数据集、警方通报案例等多种渠道扩充样本，并制定统一的标注规范，双人交叉标注，保证数据质量。', style='List Style')

doc.add_paragraph('（2）模型在长短文本混合场景下识别准确率波动较大。解决方法：对比不同模型的适用场景，增加数据增强手段，通过调整卷积核尺寸优化TextCNN对不同长度文本的适应性。', style='List Style')

doc.add_paragraph('（3）Docker部署环境配置复杂，依赖库版本冲突。解决方法：梳理依赖版本，编写Dockerfile与docker-compose.yml，固定基础镜像版本，实现环境的可复现部署。', style='List Style')

# 三、经费开支与报销情况
doc.add_paragraph('三、经费开支与报销情况', style='Heading 1 Style')

doc.add_paragraph('本项目经费严格按照学校大创经费管理规定使用，主要支出包括：', style='Body Style')

doc.add_paragraph('（1）资料费：购买相关专业书籍、文献检索费用；', style='List Style')

doc.add_paragraph('（2）耗材费：打印纸、U盘等办公耗材；', style='List Style')

doc.add_paragraph('（3）测试材料费：数据集采集与标注相关费用；', style='List Style')

doc.add_paragraph('（4）差旅费：参加学术交流、项目调研的交通费用；', style='List Style')

doc.add_paragraph('（5）其他费用：云服务器测试费用、软件相关服务费。', style='List Style')

doc.add_paragraph('经费使用规范，所有支出均有正规票据，符合学校经费管理要求。具体金额以实际报销票据为准。', style='Body Style')

# 保存文件
output_path = r'D:\train-test\大创项目结题报告.docx'
doc.save(output_path)
print(f'文档已保存到: {output_path}')
