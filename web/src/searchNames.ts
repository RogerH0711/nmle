// 題庫搜尋用的「同一個東西的不同寫法」。考卷橫跨 105–115 年，不同出題老師的用字不一樣（腎小球 10 題、腎絲球 22 題），
// 搜其中一種要兩種都找得到。12/25 整理：每組都對過題庫裡它們後面括號的英文，確定是同一個意思才放在一起。
// 刻意不收的：催乳素（題庫裡是人類胎盤泌乳激素）、組胺（多半是組胺酸）、單核細胞（也指 mononuclear cell）、
// 皮質固醇、特異度（統計用語，和專一性混在一起會找到一堆免疫題）、阻斷劑（不等於拮抗劑，類別在 concepts.json）。

/** 同一個字的不同寫法，比對前都換成同一個。鍵盤打不出或手機會自動換掉的符號也在這裡 */
export const SAME_CHAR: Record<string, string> = {
  '’': "'", '‘': "'", '′': "'", '´': "'", // iPhone 的鍵盤預設打彎的引號（Parkinson’s）
  '‐': '-', '‑': '-', '‒': '-', '–': '-', '—': '-', '―': '-', '−': '-', '─': '-',
  '∕': '/', '⁄': '/',
  醣: '糖', 癥: '症', 痲: '麻', 粘: '黏', 腭: '顎', 齶: '顎', 睾: '睪', 臏: '髕', 週: '周', 佈: '布', 霉: '黴', 鍊: '鏈', 昇: '升',
  沈: '沉', 瘺: '瘻', 皰: '疱', 恒: '恆', 溼: '濕', 汙: '污', 裏: '裡', 啓: '啟', 臺: '台', 佔: '占', 蹠: '跖', 碱: '鹼', 脢: '酶', ㄧ: '一',
}

/** 同一個名詞的不同寫法，一行一組，用「|」分開；可以是別的詞的一部分（腎小球腎炎 → 腎絲球腎炎） */
export const SAME_NAMES = `
前列腺|攝護腺
腎絲球|腎小球
粒線體|線粒體|粒腺體
溶酶體|溶小體|溶體
過氧化酶體|過氧化小體|過氧化體
高爾基氏體|高基氏體|高爾基體|高基體
星狀膠質細胞|星狀膠細胞|星形膠質細胞|星形膠細胞|星狀細胞
寡突膠質細胞|寡樹突膠細胞|寡樹突細胞|寡突膠細胞|寡突細胞
許旺氏細胞|許旺細胞|施旺細胞|神經膜細胞
蝕骨細胞|破骨細胞|噬骨細胞
成骨細胞|造骨細胞
嗜中性白血球|嗜中性球
嗜伊紅性白血球|嗜酸性白血球|嗜伊紅白血球|嗜伊紅球|嗜酸性球
嗜鹼性白血球|嗜鹼性球
單核白血球|單核球
t淋巴細胞|t淋巴球|t細胞
b淋巴細胞|b淋巴球|b細胞
自然殺手細胞|自然殺傷細胞|nk細胞
樹突狀細胞|樹突細胞
近端腎小管|近側腎小管|近端曲小管|近端小管|近曲小管
遠端腎小管|遠側腎小管|遠端曲小管|遠端小管|遠曲小管
集尿小管|集尿管|集合管|收集管
亨利氏環|亨利環|亨氏環
下視丘|下丘腦
視丘|丘腦
橋腦|腦橋
延髓|延腦
腦下垂體|腦下腺|腦垂腺|腦垂體|垂體
海馬迴|海馬體|海馬
杏仁核|杏仁體
橫膈膜|橫隔膜|橫膈|橫隔|膈肌
蜘蛛網膜|蜘蛛膜|蛛網膜
腦脊髓液|腦脊液
下頷|下頜|下顎
上頷|上頜|上顎
迴腸|回腸
薦骨|骶骨
薦神經|骶神經
雌激素|動情激素|動情素|雌性素
黃體激素|黃體素|黃體酮|助孕酮|助孕素
黃體生成素|黃體促素|黃體刺激素|黃體成長激素|黃體化激素
濾泡刺激激素|濾泡刺激素|濾泡促素
促腎上腺皮質激素|促腎上腺皮質素|腎上腺皮質促素|腎上腺皮質刺激素|皮促素
促甲狀腺激素|促甲狀腺素|甲狀腺刺激素|甲狀腺促素|甲促素
甲狀腺荷爾蒙|甲狀腺激素|甲狀腺素
生長荷爾蒙|生長激素
泌乳激素|泌乳素|催乳激素
抗利尿荷爾蒙|抗利尿激素|抗利尿素|血管加壓素
血管張力素|血管收縮素
升糖素|胰高血糖素
睪固酮|睪丸酮|睪酮
血清張力素|血清素
葡萄糖新生|糖質新生|糖新生
天門冬胺酸|天冬胺酸
天門冬醯胺|天冬醯胺
麩醯胺酸|麩胺醯胺
羥丁胺酸|蘇胺酸|酥胺酸
穀胱甘肽|麩胱甘肽|榖胱甘肽
三酸甘油酯|三酸甘油脂|三醯甘油
介白素|介白質|間白素|白介素
細胞激素|細胞介素|細胞因子|細胞素
趨化激素|趨化因子|趨化素
肌凝蛋白|肌球蛋白
旋轉素|旋光素|肌鈣蛋白
攜鈣素|鈣調蛋白|鈣調素
肌紅蛋白|肌紅素
血紅蛋白|血紅素
白蛋白|清蛋白
轉胺酶|轉氨酶|胺基轉移酶|胺基轉換酶
轉化酶|轉換酶|轉化酵素|轉換酵素
接受器|接受體|受體|受器
專一性|特異性
促效劑|致效劑
功能|機能
自體免疫|自身免疫
黴菌|真菌
頭芽孢菌素|頭孢菌素
弓漿蟲|弓形蟲|弓蟲
麻瘋|漢生病|癩病
甲狀腺功能亢進|甲狀腺機能亢進|甲狀腺亢進|甲亢
思覺失調|精神分裂
帕金森|巴金森
庫欣|庫興
葛瑞夫茲|格雷夫|葛雷夫
克隆氏|克羅恩
鐮刀型|鐮刀狀|鐮形|鐮狀
海洋性貧血|地中海貧血
相對危險|相對風險
世代研究|世代追蹤|隊列研究
病例對照|個案對照
發生率|發病率
盛行率|患病率
干擾因子|干擾因素|混淆因子
信賴區間|可信區間|置信區間
維生素|維他命
乳突病毒|乳突瘤病毒|乳頭瘤病毒|乳突狀病毒
阿茲海默|阿滋海默|阿茲罕默
何杰金|何傑金|霍奇金
幽門螺旋桿菌|幽門螺桿菌|幽門桿菌
結核分枝桿菌|結核桿菌|結核菌
肺炎鏈球菌|肺炎雙球菌
淋病雙球菌|淋病菌|淋球菌
腦膜炎雙球菌|腦膜炎球菌
流行性嗜血桿菌|流感嗜血桿菌|嗜血流感桿菌|流感桿菌
克雷伯氏|克雷白氏
退伍軍人桿菌|退伍軍人菌
仙人掌桿菌|蠟狀桿菌|臘狀桿菌
破傷風桿菌|破傷風梭菌|破傷風梭狀芽孢桿菌
肉毒桿菌|肉毒梭菌
產氣莢膜梭狀芽孢桿菌|產氣莢膜梭菌|產氣莢膜桿菌
艱難梭狀芽胞桿菌|艱難梭狀芽孢桿菌|艱難梭菌|困難梭菌
白喉棒狀桿菌|白喉桿菌
粗球孢子菌|粗球黴菌
鬆脆類桿菌|脆弱類桿菌|脆弱擬桿菌
腸炎弧菌|副溶血弧菌
`.trim().split('\n')

/**
 * 短的名稱剛好是另一個詞的一部分，那是不同的東西：「白質」不要中蛋白質、「大腸」不要中大腸桿菌。
 * 括號裡是前面或後面不能接的字。只有關鍵字就是這個名稱時才看，打更長的（氣管炎）照字面找。
 * 12/25 把中英對照表的中文名稱逐一對題庫，挑出常常發生的；英文也有同樣的情形（renal 和 adrenal）。
 */
export const NOT_PART_OF = `
(蛋)白質 胰島(素) 下垂(體) (動)眼神經 腎上腺(素) 核苷(酸) (卵)圓窗 (卵)圓孔 (國蕁)麻疹 (國)麻疹病毒 (氧)核糖(核體苷) (支)氣管
大腸(桿) (副)甲狀腺 (副)甲狀腺素 (副)甲狀腺功能亢進 (胞)激素 (苯)丙胺酸 (半)胱胺酸 (副)中腎管 (玻)尿酸 胸腺(嘧)
黃體(素激生促刺成化) (軟成蝕噬破造)骨細胞 (次)黃嘌呤 (半)乳糖 皮質(醇素激類酮) (宿寄)主細胞 (類)澱粉 腺苷(酸單雙二三)
壞死(因) 脊髓(液) 纖維蛋白(原) 內皮(素) 轉移(酶核到至) (鎖)乳突(病瘤狀) 甘油(酯脂醛) (苯)丙酮(酸)
前列腺(素) 攝護腺(素)
(a)thyroid (a)thyroidgland (l)alanine (a)lactose (o)xanthine (d)renal co(2) no(23)
`.trim().split(/\s+/)

/** 中英對照表（synonyms.json 由程式產生，只收純中文的名稱）收不到的：名稱裡有單獨一個英文字母 */
export const LETTER_NAMES = [
  ['T細胞', 'T cell', 'T lymphocyte'],
  ['B細胞', 'B cell', 'B lymphocyte'],
  ['NK細胞', 'NK cell', 'natural killer cell'],
  ...['A', 'B', 'C', 'D', 'E'].flatMap((x) => [
    [`${x}型肝炎`, `hepatitis ${x}`],
    [`${x}型肝炎病毒`, `hepatitis ${x} virus`, `H${x}V`],
  ]),
  ...['A', 'B'].map((x) => [`${x}型流感`, `${x}型流行性感冒`, `influenza ${x}`]),
  ...['A', 'B', 'C', 'D', 'E', 'K'].map((x) => [`維生素${x}`, `vitamin ${x}`]),
]

/**
 * 常考的細菌、黴菌、原蟲：學名和中文。打屬名縮寫（H. pylori）也找得到，見 search.ts。
 * 中文的其他寫法（幽門桿菌）在 SAME_NAMES。
 */
export const SPECIES = `
Staphylococcus aureus|金黃色葡萄球菌; Staphylococcus epidermidis|表皮葡萄球菌; Streptococcus pneumoniae|肺炎鏈球菌
Streptococcus pyogenes|化膿性鏈球菌|A群鏈球菌; Streptococcus agalactiae|無乳鏈球菌|B群鏈球菌; Enterococcus faecalis|糞腸球菌
Escherichia coli|大腸桿菌; Klebsiella pneumoniae|克雷伯氏; Pseudomonas aeruginosa|綠膿桿菌; Haemophilus influenzae|流感嗜血桿菌
Neisseria gonorrhoeae|淋病雙球菌; Neisseria meningitidis|腦膜炎雙球菌; Legionella pneumophila|退伍軍人菌
Helicobacter pylori|幽門螺旋桿菌; Vibrio cholerae|霍亂弧菌; Vibrio parahaemolyticus|腸炎弧菌; Vibrio vulnificus|創傷弧菌
Mycobacterium tuberculosis|結核桿菌; Mycobacterium leprae|痲瘋桿菌; Bacillus anthracis|炭疽桿菌; Bacillus cereus|仙人掌桿菌
Clostridium tetani|破傷風桿菌; Clostridium botulinum|肉毒桿菌; Clostridium perfringens|產氣莢膜梭菌
Clostridium difficile|Clostridioides difficile|艱難梭菌; Corynebacterium diphtheriae|白喉桿菌; Listeria monocytogenes|李斯特菌
Bacteroides fragilis|鬆脆類桿菌; Bordetella pertussis|百日咳桿菌; Yersinia pestis|鼠疫桿菌; Mycoplasma pneumoniae|肺炎黴漿菌
Chlamydia trachomatis|砂眼披衣菌; Treponema pallidum|梅毒螺旋體; Candida albicans|白色念珠菌; Cryptococcus neoformans|新型隱球菌
Histoplasma capsulatum|莢膜組織胞漿菌; Coccidioides immitis|粗球黴菌; Toxoplasma gondii|弓漿蟲; Entamoeba histolytica|痢疾阿米巴
Trichomonas vaginalis|陰道滴蟲; Giardia lamblia|梨形鞭毛蟲; Plasmodium falciparum|惡性瘧原蟲; Plasmodium vivax|間日瘧原蟲
Plasmodium malariae|三日瘧原蟲; Plasmodium ovale|卵形瘧原蟲
`

/**
 * 縮寫、全名、中文。題庫多半寫全名或中文（下腔靜脈 17 題，沒有一題寫 IVC），打縮寫要找得到；打全名也找只寫縮寫的。
 * 12/25 整理，全名和中文幾乎都在題庫或詳解裡出現過。有 * 的縮寫在題庫裡還有別的意思（TTP 也是胸腺苷三磷酸），打全名時不找它。
 */
export const ABBREVIATIONS = `
HPV|human papillomavirus|papillomavirus|乳突病毒; EBV|Epstein-Barr virus|Epstein-Barr|EB病毒; CMV|cytomegalovirus|巨細胞病毒
HSV|herpes simplex virus|herpes simplex|單純疱疹; VZV|varicella-zoster virus|varicella-zoster|水痘帶狀疱疹|帶狀疱疹
HIV|human immunodeficiency virus|人類免疫缺乏病毒|人類免疫不全病毒|人類免疫缺失病毒|愛滋病毒
AIDS|acquired immune deficiency syndrome|後天性免疫缺乏|愛滋病; RSV|respiratory syncytial virus|呼吸道融合病毒|呼吸道細胞融合病毒
IgA|immunoglobulin A|免疫球蛋白A; IgD|immunoglobulin D|免疫球蛋白D; IgE|immunoglobulin E|免疫球蛋白E
IgG|immunoglobulin G|免疫球蛋白G; IgM|immunoglobulin M|免疫球蛋白M
HTLV|human T-lymphotropic; MRSA|methicillin-resistant; TB*|tuberculosis|結核病|肺結核

SLE|systemic lupus erythematosus|全身性紅斑性狼瘡|紅斑性狼瘡; MS*|multiple sclerosis|多發性硬化症; ALS|amyotrophic lateral sclerosis
RA*|rheumatoid arthritis|類風濕性關節炎; OA*|osteoarthritis|退化性關節炎; AD*|Alzheimer's disease|Alzheimer|阿茲海默
HD*|Huntington's disease|Huntington; CJD|Creutzfeldt-Jakob; COPD|chronic obstructive pulmonary disease|慢性阻塞性肺病|慢性阻塞性肺
ARDS|acute respiratory distress syndrome|急性呼吸窘迫|呼吸窘迫症候群; IPF|idiopathic pulmonary fibrosis|特發性肺纖維化
DM*|diabetes mellitus|糖尿病; DI*|diabetes insipidus|尿崩症; DKA|酮酸中毒; PKU|phenylketonuria|苯丙酮尿症; CAH|congenital adrenal hyperplasia|先天性腎上腺增生
HTN|hypertension|高血壓; MI*|myocardial infarction|心肌梗塞; CAD|coronary artery disease|冠狀動脈疾病; CHF|congestive heart failure|鬱血性心衰竭
AF*|atrial fibrillation|心房顫動; AAA|abdominal aortic aneurysm|腹主動脈瘤; DVT|deep vein thrombosis|深層靜脈血栓; PE*|pulmonary embolism|肺栓塞
VSD|ventricular septal defect|心室中隔缺損; ASD|atrial septal defect|心房中隔缺損; PDA|patent ductus arteriosus; TOF*|tetralogy of Fallot
DIC|disseminated intravascular coagulation|瀰漫性血管內凝血|瀰散性血管內凝血|播散性血管內凝血
ITP|immune thrombocytopenic purpura|idiopathic thrombocytopenic purpura|免疫性血小板; TTP*|thrombotic thrombocytopenic purpura|栓塞性血小板低下紫斑|血栓性血小板
HUS|hemolytic uremic syndrome|hemolytic-uremic syndrome|溶血性尿毒; GERD|gastroesophageal reflux|胃食道逆流; PUD|peptic ulcer|消化性潰瘍
IBD|inflammatory bowel disease|發炎性腸|炎症性腸; UC*|ulcerative colitis|潰瘍性大腸炎|潰瘍性結腸炎; UTI|urinary tract infection|泌尿道感染; STD|性傳染病
CML|chronic myeloid leukemia|chronic myelogenous leukemia|慢性骨髓性白血病; AML|acute myeloid leukemia|acute myelogenous leukemia|急性骨髓性白血病
CLL|chronic lymphocytic leukemia|慢性淋巴球性白血病; ALL*|acute lymphoblastic leukemia|acute lymphocytic leukemia|急性淋巴性白血病|急性淋巴母細胞白血病
SCC|squamous cell carcinoma|鱗狀細胞癌|鱗狀上皮細胞癌|鱗狀上皮癌; HCC|肝細胞癌; RCC|renal cell carcinoma|腎細胞癌
FAP|familial adenomatous polyposis|家族性結腸息肉; HNPCC|hereditary nonpolyposis colon cancer|遺傳性非息肉病大腸癌; MEN*|multiple endocrine neoplasia
SCID|severe combined immunodeficiency|嚴重混合性免疫; CGD|chronic granulomatous disease|慢性肉芽腫病|慢性肉芽腫疾病; GVHD|graft-versus-host disease|移植物對抗宿主
BPH|benign prostatic hyperplasia|benign prostatic hypertrophy|前列腺肥大|前列腺增生; PCOS|polycystic ovary|多囊性卵巢; FSGS|focal segmental glomerulosclerosis

LH|luteinizing hormone|黃體生成素; FSH|follicle-stimulating hormone|濾泡刺激素; TSH|thyroid-stimulating hormone|促甲狀腺素
ACTH|adrenocorticotropic hormone|corticotropin|促腎上腺皮質素; GH|growth hormone|生長激素; PRL|prolactin|泌乳素; PTH|parathyroid hormone|副甲狀腺素
ADH|antidiuretic hormone|vasopressin|抗利尿激素; AVP|vasopressin|抗利尿激素; ANP|atrial natriuretic peptide|心房利鈉; BNP|brain natriuretic peptide
GnRH|gonadotropin-releasing hormone|性釋素; CRH|corticotropin-releasing hormone|皮釋素; hCG|human chorionic gonadotropin|chorionic gonadotropin
EPO|erythropoietin|紅血球生成素; CCK|cholecystokinin|膽囊收縮素; VIP|vasoactive intestinal peptide|vasoactive intestinal; GLP-1|glucagon-like peptide-1|類升糖素胜肽
DHT|dihydrotestosterone|二氫睪固酮; VEGF|vascular endothelial growth factor|血管內皮生長因子; EGFR|epidermal growth factor receptor|表皮生長因子受體|上皮生長因子受體
ACh|acetylcholine|乙醯膽鹼; 5-HT|serotonin|血清素; NE*|norepinephrine|正腎上腺素; NO*|nitric oxide|一氧化氮; MAO|monoamine oxidase|單胺氧化酶

TNF|tumor necrosis factor|腫瘤壞死因子; IFN|interferon|干擾素; MHC|major histocompatibility complex|主要組織相容; HLA|human leukocyte antigen|人類白血球抗原
TCR|T cell receptor|T細胞受器; TLR|toll-like receptor|類鐸受體; LPS|lipopolysaccharide|脂多醣; APC*|antigen-presenting cell|抗原呈獻細胞|抗原呈現細胞
DC*|dendritic cell|樹突細胞; CTL|cytotoxic T lymphocyte|cytotoxic T cell|毒殺性T細胞|毒殺T細胞; ADCC|antibody-dependent cell-mediated cytotoxicity|抗體依賴
ANA|antinuclear antibody|抗核抗體; ANCA|antineutrophil cytoplasmic|抗嗜中性球細胞質; CRP|C-reactive protein|C-反應蛋白; MALT|mucosa-associated lymphoid tissue|黏膜相關淋巴組織
RBC|red blood cell|erythrocyte|紅血球; WBC|white blood cell|leukocyte|白血球; PMN|neutrophil|嗜中性球

PCR|polymerase chain reaction|聚合酶連鎖反應|聚合酶鏈鎖反應; G6PD|glucose-6-phosphate dehydrogenase; PDH|pyruvate dehydrogenase|丙酮酸脫氫酶; CoQ|coenzyme Q|ubiquinone|輔酶Q
PLP|pyridoxal phosphate|磷酸吡哆醛; TPP|thiamine pyrophosphate; PKA|protein kinase A|蛋白激酶A; PKC|protein kinase C; cAMP|cyclic AMP|環腺苷酸
GLUT|glucose transporter|葡萄糖運輸|葡萄糖轉運; GPCR|G protein-coupled receptor|G蛋白耦合受體; NER|nucleotide excision repair|核苷酸切除修復; BER|base excision repair|鹼基切除修復
MMR*|mismatch repair|錯配修復; LDL|low-density lipoprotein|低密度脂蛋白; HDL|high-density lipoprotein|高密度脂蛋白; TG*|triglyceride|triacylglycerol|三酸甘油酯

GFR|glomerular filtration rate|腎絲球過濾率; RBF|renal blood flow|腎血流; FRC|functional residual capacity|功能性肺餘|功能肺餘; TLC|total lung capacity|總肺
RV*|residual volume|肺餘容積; CO*|cardiac output|心輸出量; SV*|stroke volume|心搏量; BP*|血壓; HR*|心跳速率|心跳; IOP|眼壓; ICP|顱內壓|腦壓; ECF|extracellular fluid|細胞外液
TAL|thick ascending limb; JGA|juxtaglomerular|近腎絲球; AP*|action potential|動作電位; SR*|sarcoplasmic reticulum|肌漿網; RER|rough endoplasmic reticulum|粗糙內質網
SER|smooth endoplasmic reticulum|平滑內質網; BBB|blood-brain barrier|血腦障壁|血腦屏障; CSF*|cerebrospinal fluid|腦脊髓液; CNS|中樞神經; PNS|周邊神經; ANS|autonomic nervous system|自主神經
SCN|suprachiasmatic nucleus|視交叉上核; PVN|paraventricular nucleus|室旁核; UMN|upper motor neuron|上運動神經元; LMN|lower motor neuron|下運動神經元; NMJ|neuromuscular junction
REM|rapid eye movement|快速動眼; ECG|electrocardiogram|心電圖; EKG|electrocardiogram|心電圖; EEG|腦電圖|腦波; GI|gastrointestinal|腸胃道|胃腸道

IVC|inferior vena cava|下腔靜脈; SVC|superior vena cava|上腔靜脈; SMA*|superior mesenteric artery|上腸繫膜動脈; IMA|inferior mesenteric artery|下腸繫膜動脈
ICA|internal carotid artery|內頸動脈; ACA|anterior cerebral artery|大腦前動脈|前大腦動脈; MCA|middle cerebral artery|大腦中動脈|中大腦動脈; PCA*|posterior cerebral artery|大腦後動脈|後大腦動脈
LAD*|left anterior descending|左前降支|前室間動脈; SCM|sternocleidomastoid|胸鎖乳突肌; ACL|anterior cruciate ligament|前十字韌帶

CI*|confidence interval|信賴區間; OR*|odds ratio|勝算比; RR*|relative risk|相對危險; RCT|randomized controlled trial|隨機對照; BMI|body mass index
INH|isoniazid; MTX|methotrexate; PTU|propylthiouracil; AZT|zidovudine; 5-FU|fluorouracil; ACE|angiotensin-converting enzyme|血管張力素轉換酶; PSA|prostate specific antigen|前列腺特定抗原|前列腺特異抗原; AFP|α-fetoprotein
`

/** 希臘字母的英文念法：TNF-alpha、beta-blocker、IFN-gamma */
export const GREEK: Record<string, string> = {
  alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', zeta: 'ζ', kappa: 'κ', lambda: 'λ', sigma: 'σ', omega: 'ω',
}
