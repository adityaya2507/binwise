// Fixed values used across the app.

export const MAX_IMAGE_SIDE = 1024;
export const JPEG_QUALITY = 0.8;
export const MAX_HISTORY = 30;
export const STATE_KEY = "binwise_state_v2";
export const SETTINGS_KEY = "binwise_settings_v2";
export const DAY_MS = 24 * 60 * 60 * 1000;
export const LOW_CONFIDENCE = 60;
export const MIN_TEXT_SCALE = 100;
export const MAX_TEXT_SCALE = 200;
export const TEXT_SCALE_STEP = 10;
export const CAPTION_LINGER_MS = 1500;
export const TOAST_MS = 3500;

// Speech (TTS + voice input) locale for each language code
export const SPEECH_LOCALES = {
  en: "en-US", es: "es-US", zh: "zh-CN", ru: "ru-RU", bn: "bn-IN", ht: "fr-HT",
  ko: "ko-KR", ar: "ar-SA", fr: "fr-FR", hi: "hi-IN", mr: "mr-IN",
};
export const RTL_LANGUAGES = ["ar"];

// Each bin: color, icon, a pattern class (so color is never the only cue) and a vibration pattern
// (so deaf / hard-of-hearing users and screen-off users can feel the result).
/** An icon from the page's SVG sprite (index.html). */
export const ico = (name) => `<svg class="ico" aria-hidden="true" focusable="false"><use href="#i-${name}"/></svg>`;

export const BINS = {
  BLUE_RECYCLING:  { color: "#1764d6", icon: ico("can"), pattern: "pat-dots",    vibrate: [80],                diverted: true },
  GREEN_PAPER:     { color: "#23843a", icon: ico("box"), pattern: "pat-lines",   vibrate: [80, 60, 80],        diverted: true },
  BROWN_COMPOST:   { color: "#8a5426", icon: ico("leaf"), pattern: "pat-waves",   vibrate: [200],               diverted: true },
  TRASH:           { color: "#383d44", icon: ico("trash"), pattern: "pat-none",    vibrate: [300, 100, 300],     diverted: false },
  UNKNOWN:         { color: "#5f6b66", icon: ico("question"), pattern: "pat-none",    vibrate: [30, 60, 30], diverted: false },
  SPECIAL_DROPOFF: { color: "#c96500", icon: ico("bolt"), pattern: "pat-zigzag",  vibrate: [60, 40, 60, 40, 60], diverted: true },
  DONATE_REUSE:    { color: "#7b3fa0", icon: ico("heart"), pattern: "pat-cross",   vibrate: [120, 80, 120],      diverted: true },
};

export const QUICK_ITEMS = [
  "Greasy pizza box", "Iced coffee cup with lid & straw", "Chip bag", "Old phone charger",
  "Styrofoam takeout box", "Banana peel", "Amazon box", "Vape pen", "Broken drinking glass",
];

// Materials a rider can pick when BinWise isn't sure (or got it wrong). Values are rule categories.
export const MATERIAL_CHOICES = [
  ["paper", "Paper"], ["cardboard", "Cardboard"], ["paper_cup", "Paper cup"], ["rigid_plastic", "Hard plastic"],
  ["soft_plastic", "Plastic bag / film / wrapper"], ["foam", "Foam"], ["metal", "Metal"],
  ["glass_bottle_jar", "Glass bottle or jar"], ["glass_other", "Other glass / ceramic"], ["carton", "Carton"],
  ["food_scraps", "Food"], ["food_soiled_paper", "Greasy or food-soiled paper"], ["textiles", "Clothing / fabric"],
  ["electronics", "Electronics"], ["battery_rechargeable", "Rechargeable battery"], ["battery_alkaline", "AA/AAA battery"],
];
