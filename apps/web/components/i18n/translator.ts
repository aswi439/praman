import dict1 from "./data/dict_1.json";
import dict2 from "./data/dict_2.json";
import dict3 from "./data/dict_3.json";
import dict4 from "./data/dict_4.json";

export type Locale = "en" | "hi" | "te";

export const SUPPORTED_LOCALES: Array<{ code: Locale; label: string; shortLabel: string; nativeName: string }> = [
  { code: "en", label: "English", shortLabel: "EN", nativeName: "English" },
  { code: "hi", label: "Hindi", shortLabel: "हिं", nativeName: "हिन्दी" },
  { code: "te", label: "Telugu", shortLabel: "తె", nativeName: "తెలుగు" },
];

type TranslationTuple = [string, string];

const EXACT_MAP = new Map<string, TranslationTuple>();
const LOWER_MAP = new Map<string, TranslationTuple>();

for (const chunk of [dict1, dict2, dict3, dict4] as unknown as Record<string, string[]>[]) {
  for (const [key, value] of Object.entries(chunk)) {
    if (!Array.isArray(value) || value.length < 2) continue;
    const tuple: TranslationTuple = [value[0], value[1]];
    EXACT_MAP.set(key, tuple);
    const lower = key.toLowerCase();
    if (!LOWER_MAP.has(lower)) {
      LOWER_MAP.set(lower, tuple);
    }
  }
}

const TECHNICAL_ID_RE =
  /^(?:https?:\/\/|\/[a-z0-9/_-]+|[a-z]{2,5}_[0-9A-Za-z]{6,}|[A-Za-z0-9._-]+@[A-Za-z0-9.-]+|[A-Z0-9_-]+:\d+|v?\d+(?:\.\d+)+|[+\-]?[\d,.\s/%]+(?:ms|s|m|h|d|KB|MB|GB|TB|B|px|rem|em|%)?)$/i;

const UNIT_WORDS: Record<string, [string, string]> = {
  project: ["प्रोजेक्ट", "ప్రాజెక్ట్"],
  projects: ["प्रोजेक्ट्स", "ప్రాజెక్ట్‌లు"],
  task: ["कार्य", "పని"],
  tasks: ["कार्य", "పనులు"],
  source: ["स्रोत", "సోర్స్"],
  sources: ["स्रोत", "సోర్స్‌లు"],
  output: ["आउटपुट", "అవుట్‌పుట్"],
  outputs: ["आउटपुट", "అవుట్‌పుట్‌లు"],
  artifact: ["आर्टिफैक्ट", "ఆర్టిఫ్యాక్ట్"],
  artifacts: ["आर्टिफैक्ट", "ఆర్టిఫ్యాక్ట్‌లు"],
  file: ["फ़ाइल", "ఫైల్"],
  files: ["फ़ाइलें", "ఫైళ్లు"],
  deliverable: ["डिलीवरेबल", "డెలివరబుల్"],
  deliverables: ["डिलीवरेबल्स", "డెలివరబుల్స్"],
  transformation: ["रूपांतरण", "రూపాంతరణ"],
  transformations: ["रूपांतरण", "రూపాంతరణలు"],
  review: ["समीक्षा", "సమీక్ష"],
  reviews: ["समीक्षाएँ", "సమీక్షలు"],
  supervisor: ["पर्यवेक्षक", "సూపర్‌వైజర్"],
  supervisors: ["पर्यवेक्षक", "సూపర్‌వైజర్‌లు"],
  notification: ["सूचना", "నోటిఫికేషన్"],
  notifications: ["सूचनाएँ", "నోటిఫికేషన్‌లు"],
  warning: ["चेतावनी", "హెచ్చరిక"],
  warnings: ["चेतावनियाँ", "హెచ్చరికలు"],
  issue: ["समस्या", "సమస్య"],
  issues: ["समस्याएँ", "సమస్యలు"],
  item: ["आइटम", "అంశం"],
  items: ["आइटम", "అంశాలు"],
  version: ["संस्करण", "వెర్షన్"],
  versions: ["संस्करण", "వెర్షన్‌లు"],
  chunk: ["खंड", "భాగం"],
  chunks: ["खंड", "భాగాలు"],
  section: ["अनुभाग", "విభాగం"],
  sections: ["अनुभाग", "విభాగాలు"],
  claim: ["दावा", "క్లెయిమ్"],
  claims: ["दावे", "క్లెయిమ్‌లు"],
  skill: ["कौशल", "నైపుణ్యం"],
  skills: ["कौशल", "నైపుణ్యాలు"],
  model: ["मॉडल", "మోడల్"],
  models: ["मॉडल", "మోడళ్లు"],
  agent: ["एजेंट", "ఏజెంట్"],
  agents: ["एजेंट", "ఏజెంట్లు"],
  alert: ["चेतावनी", "హెచ్చరిక"],
  alerts: ["चेतावनियाँ", "హెచ్చరికలు"],
  request: ["अनुरोध", "అభ్యర్థన"],
  requests: ["अनुरोध", "అభ్యర్థనలు"],
  selected: ["चयनित", "ఎంచుకోబడింది"],
  active: ["सक्रिय", "యాక్టివ్"],
  pending: ["लंबित", "పెండింగ్"],
  approved: ["स्वीकृत", "ఆమోదించబడింది"],
  rejected: ["अस्वीकृत", "తిరస్కరించబడింది"],
  awaiting: ["प्रतीक्षारत", "వేచి ఉంది"],
  ready: ["तैयार", "సిద్ధంగా ఉంది"],
  available: ["उपलब्ध", "అందుబాటులో ఉంది"],
  failed: ["विफल", "విఫలమైంది"],
  completed: ["पूर्ण", "పూర్తయింది"],
};

const FRAGMENT_MAP: Record<string, [string, string]> = {
  "ACTIVE SESSION": ["सक्रिय सत्र", "యాక్టివ్ సెషన్"],
  "AI verification is advisory. Approval acts on version": ["AI सत्यापन केवल सलाह के लिए है। स्वीकृति संस्करण पर लागू होती है", "AI ధృవీకరణ సలహా మాత్రమే. ఆమోదం ఈ వెర్షన్‌పై వర్తిస్తుంది"],
  "All outputs": ["सभी आउटपुट", "అన్ని అవుట్‌పుట్‌లు"],
  "Approval required": ["स्वीकृति आवश्यक", "ఆమోదం అవసరం"],
  "Approve version": ["संस्करण स्वीकृत करें", "వెర్షన్‌ను ఆమోదించండి"],
  "Approved versions": ["स्वीकृत संस्करण", "ఆమోదించిన వెర్షన్‌లు"],
  "Audiences": ["दर्शक वर्ग", "ప్రేక్షకులు"],
  "Awaiting": ["प्रतीक्षारत", "వేచి ఉన్నవి"],
  "Blocking": ["अवरोधक", "నిరోధించేవి"],
  "Bound deliverables": ["संबद्ध डिलीवरेबल्स", "బంధిత డెలివరబుల్స్"],
  "Change history": ["परिवर्तन इतिहास", "మార్పు చరిత్ర"],
  "Checkpoints": ["चेकपॉइंट", "చెక్‌పాయింట్లు"],
  "Claims": ["दावे", "క్లెయిమ్‌లు"],
  "Classification decisions": ["वर्गीकरण निर्णय", "వర్గీకరణ నిర్ణయాలు"],
  "Contradictions": ["विरोधाभास", "వైరుధ్యాలు"],
  "Creates a real transformation request from the same sources and configuration. When it completes, a new version": ["समान स्रोतों और कॉन्फ़िगरेशन से वास्तविक रूपांतरण अनुरोध बनाता है। पूरा होने पर एक नया संस्करण", "అదే సోర్స్‌లు మరియు కాన్ఫిగరేషన్ నుండి అసలు రూపాంతరణ అభ్యర్థనను సృష్టిస్తుంది. పూర్తయినప్పుడు కొత్త వెర్షన్"],
  "Current approval": ["वर्तमान स्वीकृति", "ప్రస్తుత ఆమోదం"],
  "Current page": ["वर्तमान पृष्ठ", "ప్రస్తుత పేజీ"],
  "Detectors": ["डिटेक्टर", "డిటెక్టర్లు"],
  "Disclosure decisions": ["प्रकटीकरण निर्णय", "బహిర్గత నిర్ణయాలు"],
  "Download selected files": ["चयनित फ़ाइलें डाउनलोड करें", "ఎంచుకున్న ఫైళ్లను డౌన్‌లోడ్ చేయండి"],
  "Evidence records": ["साक्ष्य रिकॉर्ड", "ఆధార రికార్డులు"],
  "Export & download all approved": ["सभी स्वीकृत निर्यात व डाउनलोड करें", "ఆమోదించినవన్నీ ఎగుమతి & డౌన్‌లోడ్ చేయండి"],
  "Exports": ["निर्यात", "ఎగుమతులు"],
  "File": ["फ़ाइल", "ఫైల్"],
  "Findings": ["निष्कर्ष", "గుర్తింపులు"],
  "Formats": ["प्रारूप", "ఫార్మాట్‌లు"],
  "Generated Outputs & Artifact Previews": ["निर्मित आउटपुट और आर्टिफैक्ट पूर्वावलोकन", "రూపొందించిన అవుట్‌పుట్‌లు మరియు ఆర్టిఫ్యాక్ట్ ప్రివ్యూలు"],
  "Generated files": ["निर्मित फ़ाइलें", "సృష్టించిన ఫైళ్లు"],
  "Goal": ["लक्ष्य", "లక్ష్యం"],
  "Linked claims": ["जुड़े दावे", "లింక్ చేసిన క్లెయిమ్‌లు"],
  "Local model companion · your page": ["स्थानीय मॉडल साथी · आपका पृष्ठ", "లోకల్ మోడల్ సహాయకుడు · మీ పేజీ"],
  "Not selectable": ["चयन योग्य नहीं", "ఎంచుకోదగినది కాదు"],
  "Note": ["नोट", "గమనిక"],
  "Notes": ["नोट्स", "గమనికలు"],
  "Outcome": ["परिणाम", "ఫలితం"],
  "Pasted text": ["चिपकाया गया पाठ", "అతికించిన టెక్స్ట్"],
  "Plan version": ["योजना संस्करण", "ప్రణాళిక వెర్షన్"],
  "Planned · Phase": ["नियोजित · चरण", "ప్రణాళిక చేయబడింది · దశ"],
  "Preview": ["पूर्वावलोकन", "ప్రివ్యూ"],
  "Recent executions": ["हाल के निष्पादन", "ఇటీవలి అమలులు"],
  "Records for the selected project": ["चयनित प्रोजेक्ट के रिकॉर्ड", "ఎంచుకున్న ప్రాజెక్ట్ కోసం రికార్డులు"],
  "Registered features": ["पंजीकृत सुविधाएँ", "నమోదైన ఫీచర్లు"],
  "Reject version": ["संस्करण अस्वीकार करें", "వెర్షన్‌ను తిరస్కరించండి"],
  "Release blocked": ["रिलीज़ अवरुद्ध", "విడుదల నిరోధించబడింది"],
  "Release gates": ["रिलीज़ गेट", "విడుదల గేట్లు"],
  "Results": ["परिणाम", "ఫలితాలు"],
  "Review & approve all": ["सभी की समीक्षा और स्वीकृति करें", "అన్నింటినీ సమీక్షించి ఆమోదించండి"],
  "Saving validates the content, renders new files, re-runs security checks and creates version": ["सहेजने से सामग्री सत्यापित होती है, नई फ़ाइलें बनती हैं, सुरक्षा जाँच पुनः चलती है और नया संस्करण बनता है", "సేవ్ చేయడం వలన కంటెంట్ ధృవీకరించబడుతుంది, కొత్త ఫైళ్లు రెండర్ అవుతాయి, భద్రతా తనిఖీలు మళ్లీ నడుస్తాయి మరియు కొత్త వెర్షన్ సృష్టించబడుతుంది"],
  "Security events": ["सुरक्षा घटनाएँ", "భద్రతా సంఘటనలు"],
  "Security findings": ["सुरक्षा निष्कर्ष", "భద్రతా గుర్తింపులు"],
  "Source locations": ["स्रोत स्थान", "సోర్స్ స్థానాలు"],
  "Sources in": ["इसमें स्रोत:", "దీనిలో సోర్స్‌లు:"],
  "Speakers": ["वक्ता", "వక్తలు"],
  "Speech": ["वाक् (स्पीच)", "స్పీచ్"],
  "Stored benchmark runs": ["संग्रहीत बेंचमार्क रन", "నిల్వ చేసిన బెంచ్‌మార్క్ రన్‌లు"],
  "Submitted Sources": ["सबमिट किए गए स्रोत", "సమర్పించిన సోర్స్‌లు"],
  "Supervisor Accounts": ["पर्यवेक्षक खाते", "సూపర్‌వైజర్ ఖాతాలు"],
  "SUPERVISOR TASK & TRANSFORMATION REVIEW": ["पर्यवेक्षक कार्य और रूपांतरण समीक्षा", "సూపర్‌వైజర్ పని & రూపాంతరణ సమీక్ష"],
  "Tasks": ["कार्य", "పనులు"],
  "Tools": ["टूल्स", "టూల్స్"],
  "Top K": ["टॉप K", "టాప్ K"],
  "URL": ["URL", "URL"],
  "Unresolved conflicts": ["अनसुलझे विरोधाभास", "పరిష్కరించని వైరుధ్యాలు"],
  "Video frames": ["वीडियो फ़्रेम", "వీడియో ఫ్రేమ్‌లు"],
  "Visual semantics": ["विज़ुअल अर्थशास्त्र", "విజువల్ సెమాంటిక్స్"],
  "Warnings": ["चेतावनियाँ", "హెచ్చరికలు"],
  "What this page will do in Phase": ["यह पृष्ठ इस चरण में क्या करेगा", "ఈ పేజీ ఈ దశలో ఏమి చేస్తుంది"],
  "artifact(s)": ["आर्टिफैक्ट", "ఆర్టిఫ్యాక్ట్(లు)"],
  "bound hash": ["संबद्ध हैश", "బౌండ్ హ్యాష్"],
  "ceiling rank": ["सीमा रैंक", "సీలింగ్ ర్యాంక్"],
  "characters": ["अक्षर", "అక్షరాలు"],
  "chars": ["अक्षर", "అక్షరాలు"],
  "checked": ["जाँचा गया", "తనిఖీ చేయబడింది"],
  "conflicts": ["विरोधाभास", "వైరుధ్యాలు"],
  "context": ["संदर्भ", "సందర్భం"],
  "created.": ["बनाया गया।", "సృష్టించబడింది."],
  "detail": ["विवरण", "వివరాలు"],
  "download event(s) recorded": ["डाउनलोड घटना(एँ) दर्ज", "డౌన్‌లోడ్ సంఘటన(లు) నమోదయ్యాయి"],
  "evidence items": ["साक्ष्य आइटम", "ఆధార అంశాలు"],
  "execution ids": ["निष्पादन आईडी", "అమలు ఐడీలు"],
  "fetched": ["प्राप्त", "తీసుకోబడింది"],
  "findings": ["निष्कर्ष", "గుర్తింపులు"],
  "generated output(s)": ["निर्मित आउटपुट", "రూపొందించిన అవుట్‌పుట్(లు)"],
  "input(s)": ["इनपुट", "ఇన్‌పుట్(లు)"],
  "output(s)": ["आउटपुट", "అవుట్‌పుట్(లు)"],
  "is queued in the Admin Supervisor Hub. Download unlocks here automatically once approved.": ["प्रशासक पर्यवेक्षक हब में कतारबद्ध है। स्वीकृत होते ही डाउनलोड यहाँ स्वतः अनलॉक हो जाएगा।", "అడ్మిన్ సూపర్‌వైజర్ హబ్‌లో క్యూలో ఉంది. ఆమోదించిన వెంటనే ఇక్కడ డౌన్‌లోడ్ స్వయంచాలకంగా అన్‌లాక్ అవుతుంది."],
  "keywords": ["कीवर्ड", "కీలక పదాలు"],
  "max parallel": ["अधिकतम समानांतर", "గరిష్ట సమాంతర"],
  "optional failed": ["वैकल्पिक विफल", "ఐచ్ఛికం విఫలమైంది"],
  "permitted": ["अनुमत", "అనుమతించబడింది"],
  "project(s) in this local workspace.": ["प्रोजेक्ट इस स्थानीय कार्यक्षेत्र में हैं।", "ప్రాజెక్ట్(లు) ఈ లోకల్ వర్క్‌స్పేస్‌లో ఉన్నాయి."],
  "rank": ["रैंक", "ర్యాంక్"],
  "reviewed": ["समीक्षित", "సమీక్షించబడింది"],
  "router capability": ["राउटर क्षमता", "రౌటర్ సామర్థ్యం"],
  "shown": ["दिखाया गया", "చూపబడింది"],
  "source item(s)": ["स्रोत आइटम", "సోర్స్ అంశం(లు)"],
  "supported source → output pairs": ["समर्थित स्रोत → आउटपुट जोड़े", "మద్దతు ఉన్న సోర్స్ → అవుట్‌పుట్ జతలు"],
  "tool": ["टूल", "టూల్"],
  "unresolved conflicts": ["अनसुलझे विरोधाभास", "పరిష్కరించని వైరుధ్యాలు"],
  "version(s) cannot be approved without resolving permission/policy requirements in their individual review workspace.": ["संस्करणों को उनके व्यक्तिगत समीक्षा कार्यक्षेत्र में अनुमति/नीति आवश्यकताओं को हल किए बिना स्वीकृत नहीं किया जा सकता।", "వాటి వ్యక్తిగత సమీక్ష వర్క్‌స్పేస్‌లో అనుమతి/విధాన అవసరాలను పరిష్కరించకుండా వెర్షన్‌లను ఆమోదించలేరు."],
  "wall clock ≤": ["दीवार घड़ी समय ≤", "వాల్ క్లాక్ ≤"],
  ") ZIP": [") ZIP", ") ZIP"],
  ") — both sides preserved": [") — दोनों पक्ष सुरक्षित", ") — రెండు వైపులా భద్రపరచబడ్డాయి"],
  "). No task has run.": [")। कोई कार्य नहीं चला।", "). ఏ పని నడవలేదు."],
  ". Preview is read-only.": [". पूर्वावलोकन केवल पढ़ने के लिए है।", ". ప్రివ్యూ చదవడానికి మాత్రమే."],
  "… · stored and signature-checked": ["… · संग्रहीत और हस्ताक्षर-जाँच की गई", "… · నిల్వ చేయబడింది మరియు సంతకం-తనిఖీ చేయబడింది"],
  "STEP": ["चरण", "దశ"],
  "OCR": ["OCR", "OCR"],
};

const FRAGMENT_LOWER_MAP = new Map<string, TranslationTuple>();
for (const [k, v] of Object.entries(FRAGMENT_MAP)) {
  FRAGMENT_LOWER_MAP.set(k.toLowerCase(), v);
}

const COUNT_LABEL_RULES: Array<[RegExp, string, string]> = [
  [/^Awaiting\s*\((\d+)\)$/i, "प्रतीक्षारत ($1)", "వేచి ఉన్నవి ($1)"],
  [/^Approved\s*\((\d+)\)$/i, "स्वीकृत ($1)", "ఆమోదించబడినవి ($1)"],
  [/^Rejected\s*\((\d+)\)$/i, "अस्वीकृत ($1)", "తిరస్కరించబడినవి ($1)"],
  [/^All\s*\((\d+)\)$/i, "सभी ($1)", "అన్నీ ($1)"],
  [/^All Projects\s*\((\d+)\)$/i, "सभी प्रोजेक्ट्स ($1)", "అన్ని ప్రాజెక్ట్‌లు ($1)"],
  [/^Supervisor Accounts\s*\((\d+)\)$/i, "पर्यवेक्षक खाते ($1)", "సూపర్‌వైజర్ ఖాతాలు ($1)"],
  [/^Awaiting Admin Review\s*\((\d+)\)$/i, "प्रशासक समीक्षा की प्रतीक्षा में ($1)", "అడ్మిన్ సమీక్ష కోసం వేచి ఉంది ($1)"],
  [/^Review\s*&\s*approve\s*\((\d+)\)$/i, "समीक्षा और स्वीकृति ($1)", "సమీక్ష మరియు ఆమోదం ($1)"],
  [/^Review\s*\((\d+)\)$/i, "समीक्षा ($1)", "సమీక్ష ($1)"],
  [/^(\d+)\s+pending\s*·\s*(\d+)\s+approved(?:\s*·\s*(\d+)\s+rejected)?$/i, "$1 लंबित · $2 स्वीकृत", "$1 పెండింగ్ · $2 ఆమోదించబడినవి"],
  [/^(\d+)\s+inputs?(?:\(s\))?\s*·\s*(\d+)\s+(?:generated\s+)?outputs?(?:\(s\))?$/i, "$1 इनपुट · $2 निर्मित आउटपुट", "$1 ఇన్‌పుట్‌లు · $2 రూపొందించిన అవుట్‌పుట్‌లు"],
  [/^(\d+)\s+selected$/i, "$1 चयनित", "$1 ఎంచుకోబడ్డాయి"],
  [/^Page\s+(\d+)\s+of\s+(\d+)$/i, "पृष्ठ $1 / $2", "పేజీ $1 / $2"],
  [/^Showing\s+(\d+)\s+(?:to|–|-)\s+(\d+)(?:\s+of\s+(\d+))?$/i, "दिखाए जा रहे हैं $1–$2", "చూపిస్తోంది $1–$2"],
  [/^(\d+)\s+of\s+(\d+)$/i, "$1 / $2", "$1 / $2"],
  [/^Step\s+(\d+)\s+of\s+(\d+)$/i, "चरण $1 / $2", "దశ $1 / $2"],
];

function lookupExact(trimmed: string, locale: Exclude<Locale, "en">): string | null {
  const idx = locale === "hi" ? 0 : 1;
  const direct = EXACT_MAP.get(trimmed);
  if (direct) return direct[idx];
  const lower = LOWER_MAP.get(trimmed.toLowerCase());
  if (lower) return lower[idx];
  const fragDirect = FRAGMENT_MAP[trimmed];
  if (fragDirect) return fragDirect[idx];
  const fragLower = FRAGMENT_LOWER_MAP.get(trimmed.toLowerCase());
  if (fragLower) return fragLower[idx];
  return null;
}

function translateDynamicPattern(trimmed: string, locale: Exclude<Locale, "en">): string | null {
  const idx = locale === "hi" ? 0 : 1;

  // Special multi-part pending/approved/rejected
  const fullReviewSummary = trimmed.match(/^(\d+)\s+pending\s*·\s*(\d+)\s+approved\s*·\s*(\d+)\s+rejected$/i);
  if (fullReviewSummary) {
    const [, p, a, r] = fullReviewSummary;
    return locale === "hi" ? `${p} लंबित · ${a} स्वीकृत · ${r} अस्वीकृत` : `${p} పెండింగ్ · ${a} ఆమోదించబడినవి · ${r} తిరస్కరించబడినవి`;
  }

  for (const [re, hiTmpl, teTmpl] of COUNT_LABEL_RULES) {
    if (re.test(trimmed)) {
      return trimmed.replace(re, locale === "hi" ? hiTmpl : teTmpl);
    }
  }

  // "<N> <unit>" (e.g. "3 files", "2 file(s)", "5 notifications")
  const countUnit = trimmed.match(/^(\d+)\s+([a-z]+)(?:\(s\))?$/i);
  if (countUnit) {
    const [, num, word] = countUnit;
    const translatedWord = UNIT_WORDS[word.toLowerCase()];
    if (translatedWord) {
      return `${num} ${translatedWord[idx]}`;
    }
  }

  // Role badges & user identity prefixes
  const supBadge = trimmed.match(/^SUPERVISOR\s*·\s*(.+)$/i);
  if (supBadge) {
    const prefix = locale === "hi" ? "पर्यवेक्षक" : "సూపర్‌వైజర్";
    return `${prefix} · ${supBadge[1]}`;
  }
  const admBadge = trimmed.match(/^ADMIN\s*·\s*(.+)$/i);
  if (admBadge) {
    const prefix = locale === "hi" ? "प्रशासक" : "అడ్మిన్";
    return `${prefix} · ${admBadge[1]}`;
  }
  const signedInAs = trimmed.match(/^Signed in as\s+(.+)$/i);
  if (signedInAs) {
    return locale === "hi" ? `इस रूप में साइन इन: ${signedInAs[1]}` : `ఇలా సైన్ ఇన్ చేయబడింది: ${signedInAs[1]}`;
  }
  const localAdminPrefix = trimmed.match(/^Local admin:\s*(.+)$/i);
  if (localAdminPrefix) {
    return locale === "hi" ? `स्थानीय प्रशासक: ${localAdminPrefix[1]}` : `లోకల్ అడ్మిన్: ${localAdminPrefix[1]}`;
  }
  const localCompPage = trimmed.match(/^Local model companion\s*·\s*your page:\s*(.+)$/i);
  if (localCompPage) {
    return locale === "hi"
      ? `स्थानीय मॉडल साथी · आपका पृष्ठ: ${localCompPage[1]}`
      : `లోకల్ మోడల్ సహాయకుడు · మీ పేజీ: ${localCompPage[1]}`;
  }

  // Approval / Security / Review dynamic notifications
  const approvedByAdmin = trimmed.match(/^Approved by Admin\s*\(([^)]+)\)\s*[—–-]\s*direct PDF\/output download unlocked\.?$/i);
  if (approvedByAdmin) {
    const actor = approvedByAdmin[1];
    return locale === "hi"
      ? `प्रशासक (${actor}) द्वारा स्वीकृत — प्रत्यक्ष PDF/आउटपुट डाउनलोड अनलॉक हो गया।`
      : `అడ్మిన్ (${actor}) ద్వారా ఆమోదించబడింది — నేరుగా PDF/అవుట్‌పుట్ డౌన్‌లోడ్ అన్‌లాక్ చేయబడింది.`;
  }

  const queuedReq = trimmed.match(/^Request\s+([^\s]+)\s+is queued for Admin Security Review/i);
  if (queuedReq) {
    const reqId = queuedReq[1];
    return locale === "hi"
      ? `अनुरोध ${reqId} प्रशासक सुरक्षा समीक्षा के लिए कतारबद्ध है — स्वीकृति मिलते ही PDF/आउटपुट निर्यात अनलॉक हो जाएगा।`
      : `అభ్యర్థన ${reqId} అడ్మిన్ భద్రతా సమీక్ష కోసం క్యూలో ఉంది — ఆమోదించిన తర్వాత PDF/అవుట్‌పుట్ ఎగుమతి అన్‌లాక్ అవుతుంది.`;
  }

  const secReasonCode = trimmed.match(/^Security reason\s*\(([^)]+)\):\s*(.+)$/i);
  if (secReasonCode) {
    const code = secReasonCode[1];
    const body = translateUiText(secReasonCode[2], locale);
    return locale === "hi" ? `सुरक्षा कारण (${code}): ${body}` : `భద్రతా కారణం (${code}): ${body}`;
  }

  const notifPrefix = trimmed.match(/^Notifications:\s*(.+)$/i);
  if (notifPrefix) {
    const body = translateUiText(notifPrefix[1], locale);
    return locale === "hi" ? `सूचनाएँ: ${body}` : `నోటిఫికేషన్‌లు: ${body}`;
  }

  const itemsAwaiting = trimmed.match(/^(\d+)\s+items?\s+awaiting review$/i);
  if (itemsAwaiting) {
    return locale === "hi"
      ? `समीक्षा की प्रतीक्षा में ${itemsAwaiting[1]} आइटम`
      : `సమీక్ష కోసం వేచి ఉన్న ${itemsAwaiting[1]} అంశాలు`;
  }

  const runtimeIssues = trimmed.match(/^(\d+)\s+runtime issues?$/i);
  if (runtimeIssues) {
    return locale === "hi"
      ? `${runtimeIssues[1]} रनटाइम समस्याएँ`
      : `${runtimeIssues[1]} రన్‌టైమ్ సమస్యలు`;
  }

  const navToggleAria = trimmed.match(/^(Expand|Collapse)\s+(.+?)\s+navigation$/i);
  if (navToggleAria) {
    const [, action, target] = navToggleAria;
    const trTarget = translateUiText(target, locale);
    const isExpand = action.toLowerCase() === "expand";
    if (locale === "hi") return isExpand ? `${trTarget} नेविगेशन खोलें` : `${trTarget} नेविगेशन समेटें`;
    return isExpand ? `${trTarget} నావిగేషన్ విస్తరించు` : `${trTarget} నావిగేషన్ కుదించు`;
  }

  const incompleteInspection = trimmed.match(/^([a-z0-9]+):\s*output inspection is incomplete;\s*export requires a complete inspection\.?$/i);
  if (incompleteInspection) {
    const fmt = incompleteInspection[1];
    return locale === "hi"
      ? `${fmt}: आउटपुट निरीक्षण अधूरा है; निर्यात के लिए पूर्ण निरीक्षण या पुष्टि आवश्यक है।`
      : `${fmt}: అవుట్‌పుట్ తనిఖీ అసంపూర్ణంగా ఉంది; ఎగుమతికి పూర్తి తనిఖీ లేదా నిర్ధారణ అవసరం.`;
  }

  // Action buttons with dynamic format
  const dlFmt = trimmed.match(/^Download\s+([A-Z0-9._-]+)(?:\s+Output)?$/);
  if (dlFmt) {
    const hasOutput = /\bOutput$/i.test(trimmed);
    const fmt = dlFmt[1];
    if (locale === "hi") return hasOutput ? `${fmt} आउटपुट डाउनलोड करें` : `${fmt} डाउनलोड करें`;
    return hasOutput ? `${fmt} అవుట్‌పుట్ డౌన్‌లోడ్ చేయండి` : `${fmt} డౌన్‌లోడ్ చేయండి`;
  }
  const viewFmt = trimmed.match(/^View rendered\s+([A-Z0-9._-]+)$/);
  if (viewFmt) {
    return locale === "hi"
      ? `रेंडर किया गया ${viewFmt[1]} देखें`
      : `రెండర్ చేసిన ${viewFmt[1]} చూడండి`;
  }

  // Section / Step / Slide numbering
  const numberedLabel = trimmed.match(/^(Section|Step|Slide|Stage|Phase|Version|Page)\s+(\d+|[A-Z0-9.-]+)$/i);
  if (numberedLabel) {
    const key = lookupExact(numberedLabel[1], locale);
    if (key) return `${key} ${numberedLabel[2]}`;
  }

  // Key: Value labels ("Created ...", "Status: ...", "Project: ...", etc.)
  const keyValColon = trimmed.match(
    /^(Project|Folder|Task|Deliverable|Output|Source|Status|State|Format|Model|Mode|Audience|Tone|Focus|Target|Emp ID|User ID|Role|Created|Updated|Submitted|Requested|Reviewed|Approved|Rejected|Last login|Reason|Note|Alert|Error|Warning|ID|Selected|Scope|Clearance|Size|Duration):\s*(.+)$/i,
  );
  if (keyValColon) {
    const [, rawKey, rawVal] = keyValColon;
    const trKey = lookupExact(rawKey, locale) ?? rawKey;
    const trVal = translateUiText(rawVal, locale);
    return `${trKey}: ${trVal}`;
  }

  const timePrefix = trimmed.match(/^(Created|Updated|Submitted|Requested|Approved|Rejected)\s+([A-Za-z]{3}\s+\d{1,2}.*|\d{4}-\d{2}-\d{2}.*)$/);
  if (timePrefix) {
    const trKey = lookupExact(timePrefix[1], locale) ?? timePrefix[1];
    return `${trKey}: ${timePrefix[2]}`;
  }

  // Compound strings separated by middle dot (" · ")
  if (trimmed.includes(" · ")) {
    const parts = trimmed.split(" · ");
    let changed = false;
    const translatedParts = parts.map((part) => {
      const next = translateUiText(part, locale);
      if (next !== part) changed = true;
      return next;
    });
    if (changed) {
      return translatedParts.join(" · ");
    }
  }

  return null;
}

/**
 * Translate a UI string cleanly into the target locale (`en`, `hi`, `te`).
 * Preserves leading/trailing whitespace and common trailing glyphs (`→`, `:`, `*`),
 * skips IDs/URLs/numeric values, and falls back gracefully to the original text.
 */
export function translateUiText(rawText: string, locale: Locale): string {
  if (!rawText || locale === "en") return rawText;

  const leadingMatch = rawText.match(/^(\s*)/);
  const trailingMatch = rawText.match(/(\s*)$/);
  const leading = leadingMatch ? leadingMatch[1] : "";
  const trailing = trailingMatch ? trailingMatch[1] : "";
  const core = rawText.slice(leading.length, rawText.length - trailing.length);

  if (!core || TECHNICAL_ID_RE.test(core)) {
    return rawText;
  }

  // Skip strings that already contain Devanagari or Telugu script
  if (/[\u0900-\u097F\u0C00-\u0C7F]/.test(core)) {
    return rawText;
  }

  const direct = lookupExact(core, locale);
  if (direct) {
    return `${leading}${direct}${trailing}`;
  }

  const dynamic = translateDynamicPattern(core, locale);
  if (dynamic) {
    return `${leading}${dynamic}${trailing}`;
  }

  // Handle split JSX prefix with opening paren or trailing separator (e.g. "Awaiting (", "All outputs (", "ACTIVE SESSION ·")
  const splitSuffixMatch = core.match(/^(.+?)(\s*(?:\(|·|:|→|‹|›|\.\.\.|…))$/);
  if (splitSuffixMatch) {
    const [, base, suffix] = splitSuffixMatch;
    const baseHit = lookupExact(base, locale) ?? translateDynamicPattern(base, locale);
    if (baseHit) {
      return `${leading}${baseHit}${suffix}${trailing}`;
    }
  }

  // Handle split JSX fragment starting with leading separator (e.g. "· Created", ") · ")
  const splitPrefixMatch = core.match(/^(\s*(?:\)|·)\s*)(.+)$/);
  if (splitPrefixMatch) {
    const [, prefix, rest] = splitPrefixMatch;
    const restHit = lookupExact(rest, locale) ?? translateDynamicPattern(rest, locale);
    if (restHit) {
      return `${leading}${prefix}${restHit}${trailing}`;
    }
  }

  return rawText;
}
