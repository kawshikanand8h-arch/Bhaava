from base64 import b64encode

import streamlit as st


def graphic(svg: str, alt: str, *, width: str, height: int) -> str:
    """Streamlit sanitizes inline SVG elements; embed trusted graphics as images."""
    data = b64encode(svg.encode()).decode("ascii")
    return (f'<img src="data:image/svg+xml;base64,{data}" alt="{alt}" '
            f'style="display:block;width:{width};height:{height}px">')


def apply():
    st.html("""<style>
    :root {--gold:#E5AD64;--mint:#82B7B1;--dim:#A0A6B0;--line:#30343B}
    header[data-testid="stHeader"], #MainMenu, footer {display:none}
    .stMainBlockContainer {max-width:1152px;padding:1.3rem 2rem 3rem}
    .stApp, .stApp p, .stApp textarea, .stApp input, .stApp button {
      font-family:Inter,"Segoe UI","Noto Sans Malayalam",FreeSans,sans-serif;
      overflow-wrap:anywhere}
    .stApp [data-testid="stVerticalBlock"] {gap:.72rem}
    .stApp h1 {font-size:1.65rem;letter-spacing:-.035em;padding:.32rem 0}
    .stApp h3 {font-size:1.2rem;letter-spacing:-.02em}
    .st-key-dialogue textarea {font-size:1.09rem;line-height:1.5}
    .st-key-render_pair button {min-height:48px}
    .stApp h2 {font-size:1.13rem;padding:.2rem 0}
    .stApp p, .stApp label p {font-size:.90rem;line-height:1.45}
    .stApp label p, .stApp [data-testid="stCaptionContainer"] p {color:var(--dim);font-size:.82rem}
    .stApp [data-testid="stCaptionContainer"] {opacity:1!important;color:var(--dim)!important}
    .stApp [data-testid="stCaptionContainer"] p {color:var(--dim)!important;opacity:1!important}
    .stApp [data-baseweb="select"] [aria-disabled="true"] {color:var(--dim)}
    .stApp [data-baseweb="select"]>div,.stApp [data-baseweb="textarea"],
    .stApp [data-baseweb="input"] {border-radius:6px;background:#202329}
    .stApp [data-testid="stVerticalBlockBorderWrapper"],.stApp [data-testid="stForm"],
    .stApp [data-testid="stLayoutWrapper"]>div[style*="border:"] {border-color:var(--line)}
    .stApp [class*="st-key-panel_"] {background:#181A1E;border:1px solid var(--line);
       border-radius:10px;padding:17px}
    .stApp [data-testid="stForm"] {padding:0;border:0}
    .stApp button {border-radius:6px}
    .stApp button:hover {filter:brightness(1.08)}
    .stApp button[kind*="primary" i] p {font-weight:650;color:#101113}
    .stApp button[kind*="primary" i]:disabled p {color:var(--dim)}
    .brand {display:flex;align-items:center;gap:10px;font-weight:650;letter-spacing:-1px;font-size:24px}
    .flag {font-size:12px;color:var(--mint);text-align:right;font-weight:600;letter-spacing:.02em}
    .rule {height:1px;background:var(--line);margin:3px 0}
    .take {display:flex;align-items:center;justify-content:space-between;gap:8px;
           font-size:12px;color:var(--dim);flex-wrap:wrap}
    .take b {font-size:13px;color:var(--gold);letter-spacing:1.4px}
    .take.second b {color:var(--mint)}
    .stApp .st-key-panel_player_a {border-top:2px solid var(--gold)}
    .stApp .st-key-panel_player_b {border-top:2px solid var(--mint)}
    .stApp [class*="st-key-panel_player_"] [data-testid="stVerticalBlock"] {gap:.38rem}
    .st-key-workspace [role="radio"] {border-radius:6px}
    .st-key-workspace [role="radiogroup"] {gap:.35rem 1rem;flex-wrap:wrap}
    .st-key-workspace [role="radiogroup"] label>div:first-child,
    .st-key-workspace [role="radiogroup"] label>span:first-child {position:absolute;opacity:0}
    .st-key-workspace [role="radiogroup"] label {margin:0;padding:8px 0;border-bottom:2px solid transparent}
    .st-key-workspace label:has(input:checked) {border-bottom-color:var(--gold)}
    .st-key-workspace label:has(input:checked) p {color:var(--gold)}
    .st-key-workspace label:focus-within {outline:2px solid var(--mint);outline-offset:3px}
    .st-key-workspace label:hover p {color:white}
    .stApp audio {height:40px;width:100%}
    @media(max-width:750px){
      .stMainBlockContainer {padding:1rem}
      .flag {text-align:left}
      .st-key-workspace [role="radiogroup"] {gap:4px 13px}
      .st-key-studio_title [data-testid="stHorizontalBlock"] {display:grid;grid-template-columns:1fr 144px}
      .st-key-script [data-testid="stForm"] [data-testid="stVerticalBlock"] {
        display:grid;grid-template-columns:1fr 1.35fr;align-items:center}
      .st-key-studio_title [data-testid="stColumn"] {width:100%;min-width:0!important}
      .stApp h1 {font-size:1.33rem}
      .st-key-workspace label p {font-size:12px}
      .stApp [class*="st-key-panel_"] {padding:13px}
      .stApp input,.stApp textarea {font-size:16px}
      .st-key-settings [data-testid="stHorizontalBlock"],.st-key-panel_a [data-testid="stHorizontalBlock"],
      .st-key-panel_b [data-testid="stHorizontalBlock"] {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
      .st-key-settings [data-testid="stColumn"],.st-key-panel_a [data-testid="stColumn"],
      .st-key-panel_b [data-testid="stColumn"] {width:100%;min-width:0!important}
    }
    </style>""")
