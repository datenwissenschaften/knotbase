(function () {
  'use strict';

  var ROOT_ID = '_cw';
  var STYLE_ID = '_cw_style';
  var TYPING_ID = '_cwt';
  var CHAT_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3C6.48 3 2 6.92 2 11.8c0 2.2.87 4.2 2.32 5.74L3 21l4.13-1.59A10.97 10.97 0 0012 20.6c5.52 0 10-3.92 10-8.8C22 6.92 17.52 3 12 3z"/></svg>';
  var SEND_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>';
  var CLOSE_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/></svg>';
  var ROBOT = '\uD83E\uDD16';
  var DEFAULTS = {
    accent: '#6366f1',
    botName: 'AI Assistant'
  };

  var config = window.BotConfig || {};
  var scriptUrl = findWidgetScriptUrl();
  var publicOrigin = getOrigin(config.chatUrl || scriptUrl || window.location.href);
  var chatUrl = toAbsoluteUrl(config.chatUrl);
  var botId = extractBotId(chatUrl);
  var visitorId = getVisitorId();
  var storageKeys = {
    messages: botId ? 'knotbase_msgs_' + botId : null,
    greeted: botId ? 'knotbase_greeted_' + botId : null,
    humanCursor: botId ? 'knotbase_human_cursor_' + botId : null
  };
  var inlineMountObserver = null;
  var humanPollTimer = null;

  function findWidgetScriptUrl() {
    var scripts = document.getElementsByTagName('script');
    for (var i = 0; i < scripts.length; i += 1) {
      var src = scripts[i].src || '';
      if (src.indexOf('chatbot-widget.js') !== -1) return src;
    }
    return '';
  }

  function getOrigin(value) {
    try {
      return new URL(value, document.baseURI).origin;
    } catch (error) {
      return window.location.origin;
    }
  }

  function toAbsoluteUrl(value) {
    if (!value) return null;
    try {
      return new URL(value, document.baseURI).href;
    } catch (error) {
      return null;
    }
  }

  function toPublicUrl(path) {
    try { return new URL(path, publicOrigin + '/').href; } catch (error) { return path; }
  }

  function trackWidgetEvent(eventName, details) {
    if (!botId || !visitorId) return;
    details = details || {};
    fetch(toPublicUrl('/api/public/events/' + encodeURIComponent(botId)), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        event: eventName,
        visitorId: visitorId,
        label: details.label || '',
        targetUrl: details.targetUrl || ''
      }),
      credentials: 'omit',
      keepalive: true
    }).catch(function () {
      // Analytics must never interrupt the host website or the conversation.
    });
  }

  function extractBotId(value) {
    if (!value) return null;
    try {
      var match = new URL(value, document.baseURI).pathname.match(/\/chat\/([^/]+)/);
      return match ? decodeURIComponent(match[1]) : null;
    } catch (error) {
      return null;
    }
  }

  function getVisitorId() {
    var key = 'knotbase_vid';
    try {
      var stored = localStorage.getItem(key);
      if (stored) return stored;
      var created = 'vid_' + Math.random().toString(36).slice(2, 9) + '_' + Date.now().toString(36);
      localStorage.setItem(key, created);
      return created;
    } catch (error) {
      return 'vid_' + Math.random().toString(36).slice(2, 9);
    }
  }

  function detectSiteName() {
    var siteName = document.querySelector('meta[property="og:site_name"]');
    return (siteName && siteName.content ? siteName.content : document.title || '').trim() || DEFAULTS.botName;
  }

  function readJson(key, fallback) {
    if (!key) return fallback;
    try {
      var value = JSON.parse(localStorage.getItem(key) || 'null');
      return value === null ? fallback : value;
    } catch (error) {
      return fallback;
    }
  }

  function writeJson(key, value) {
    if (!key) return;
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch (error) {
      // Storage can be unavailable in privacy-restricted embeds.
    }
  }

  function removeStorage(key) {
    if (!key) return;
    try { localStorage.removeItem(key); } catch (error) {}
  }

  function parseRgbColor(value) {
    var hex = String(value || '').trim().match(/^#([0-9a-f]{3,8})$/i);
    if (hex) {
      var expanded = hex[1].length <= 4 ? hex[1].split('').map(function (part) { return part + part; }).join('') : hex[1];
      if (expanded.length === 8 && expanded.slice(6) !== 'ff') return null;
      return '#' + expanded.slice(0, 6).toLowerCase();
    }
    var match = String(value || '').match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)/i);
    if (!match || match[4] === '0') return null;
    return '#' + [match[1], match[2], match[3]].map(function (part) {
      return Number(part).toString(16).padStart(2, '0');
    }).join('');
  }

  function colorLuminance(hex) {
    var channels = String(hex || '').replace('#', '').match(/.{2}/g);
    if (!channels || channels.length < 3) return 1;
    return channels.slice(0, 3).reduce(function (sum, channel, index) {
      var value = parseInt(channel, 16) / 255;
      value = value <= 0.03928 ? value / 12.92 : Math.pow((value + 0.055) / 1.055, 2.4);
      return sum + value * [0.2126, 0.7152, 0.0722][index];
    }, 0);
  }

  function blendColors(first, second, amount) {
    var a = String(first || '').replace('#', '').match(/.{2}/g);
    var b = String(second || '').replace('#', '').match(/.{2}/g);
    if (!a || !b || a.length < 3 || b.length < 3) return first;
    return '#' + a.slice(0, 3).map(function (channel, index) {
      return Math.round(parseInt(channel, 16) * (1 - amount) + parseInt(b[index], 16) * amount).toString(16).padStart(2, '0');
    }).join('');
  }

  function safeFontFamily(value) {
    var clean = String(value || '').replace(/[;{}<>]/g, '').trim();
    return clean.slice(0, 180) || 'system-ui, sans-serif';
  }

  function isNeutralColor(hex) {
    var channels = String(hex || '').replace('#', '').match(/.{2}/g);
    if (!channels || channels.length < 3) return true;
    var values = channels.slice(0, 3).map(function (channel) { return parseInt(channel, 16); });
    return Math.max.apply(null, values) - Math.min.apply(null, values) < 18;
  }

  function firstSiteColor(elements, property, allowNeutral) {
    for (var index = 0; index < elements.length; index += 1) {
      var color = parseRgbColor(getComputedStyle(elements[index])[property]);
      if (color && (allowNeutral || !isNeutralColor(color))) return color;
    }
    return null;
  }

  function detectSiteStyle() {
    var bodyStyle = getComputedStyle(document.body);
    var rootStyle = getComputedStyle(document.documentElement);
    var background = parseRgbColor(bodyStyle.backgroundColor) || parseRgbColor(rootStyle.backgroundColor) || '#ffffff';
    var text = parseRgbColor(bodyStyle.color) || '#111111';
    var controls = Array.prototype.slice.call(document.querySelectorAll('button, a, [role="button"], input[type="submit"]'));
    var accent = firstSiteColor(controls, 'backgroundColor', false) || firstSiteColor(controls, 'color', false) || DEFAULTS.accent;
    var control = controls[0] ? getComputedStyle(controls[0]) : null;
    var radius = control ? parseFloat(control.borderRadius) : 12;
    radius = Number.isFinite(radius) ? Math.max(0, Math.min(radius, 24)) : 12;
    var isDark = colorLuminance(background) < 0.48;
    return {
      accent: accent,
      background: background,
      text: text,
      fontFamily: safeFontFamily(bodyStyle.fontFamily),
      radius: radius,
      colors: getColors(isDark, { background: background, text: text })
    };
  }

  function scrapedSiteStyle(layout, fallback) {
    if (!layout || typeof layout !== 'object') return null;
    var background = parseRgbColor(layout.backgroundColor) || fallback.background;
    var text = parseRgbColor(layout.textColor) || fallback.text;
    var accent = parseRgbColor(layout.accentColor) || fallback.accent;
    var radius = parseFloat(layout.borderRadius);
    radius = Number.isFinite(radius) ? Math.max(0, Math.min(radius, 24)) : fallback.radius;
    var isDark = colorLuminance(background) < 0.48;
    return {
      accent: accent,
      background: background,
      text: text,
      fontFamily: safeFontFamily(layout.fontFamily || fallback.fontFamily),
      radius: radius,
      colors: getColors(isDark, { background: background, text: text })
    };
  }

  function getColors(isDark, site) {
    var colors = isDark ? {
      winBg: '#0f172a', winBorder: '#334155', winShadow: '0 16px 48px rgba(0,0,0,.45)',
      botBg: '#1e293b', botText: '#f1f5f9', label: '#94a3b8', dotsBg: '#475569',
      scrollThumb: '#475569', inputBg: '#1e293b', inputText: '#f1f5f9',
      inputBorder: '#334155', placeholder: '#64748b'
    } : {
      winBg: '#ffffff', winBorder: '#f0f0f5', winShadow: '0 16px 48px rgba(0,0,0,.18)',
      botBg: '#f0f0f7', botText: '#111111', label: '#aaaaaa', dotsBg: '#bbbbbb',
      scrollThumb: '#dddddd', inputBg: '#fafafd', inputText: '#111111',
      inputBorder: '#e0e0ea', placeholder: '#bbbbbb'
    };
    if (!site) return colors;
    var surface = site.background;
    var text = site.text;
    var secondary = blendColors(surface, isDark ? '#ffffff' : '#000000', isDark ? 0.12 : 0.05);
    return {
      winBg: surface,
      winBorder: secondary,
      winShadow: isDark ? '0 16px 48px rgba(0,0,0,.45)' : '0 16px 48px rgba(0,0,0,.18)',
      botBg: secondary,
      botText: text,
      label: blendColors(text, surface, 0.45),
      dotsBg: blendColors(text, surface, 0.55),
      scrollThumb: blendColors(text, surface, 0.55),
      inputBg: surface,
      inputText: text,
      inputBorder: secondary,
      placeholder: blendColors(text, surface, 0.55)
    };
  }

  function buildCss(colors, accent, layout) {
    layout = layout || { fontFamily: 'system-ui, sans-serif', radius: 12 };
    var radius = layout.radius + 'px';
    var controlRadius = Math.max(6, layout.radius * 0.7) + 'px';
    return [
      '#_cw,#_cw *{box-sizing:border-box;font-family:', layout.fontFamily, '}',
      '#_cw_b{position:fixed;bottom:24px;right:24px;width:56px;height:56px;background:', accent, ';border-radius:50%;border:none;cursor:pointer;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 20px ', accent, '55;z-index:2147483647;transition:transform .2s}',
      '#_cw_b:hover{transform:scale(1.08)}#_cw_b svg{width:24px;height:24px;fill:#fff;transition:transform .25s}',
      '#_cw_b.open svg{transform:rotate(45deg)}#_cw_b img{width:100%;height:100%;object-fit:cover;border-radius:50%;display:block}',
      '#_cw_w{position:fixed;bottom:92px;right:24px;width:360px;height:520px;background:', colors.winBg, ';color:', colors.inputText, ';border:1px solid ', colors.winBorder, ';border-radius:', radius, ';overflow:hidden;display:flex;flex-direction:column;box-shadow:', colors.winShadow, ';z-index:2147483646;opacity:0;pointer-events:none;transform:translateY(12px) scale(.97);transition:opacity .22s,transform .22s cubic-bezier(.34,1.56,.64,1)}',
      '#_cw_w.open{opacity:1;pointer-events:all;transform:none}',
      '#_cw_h{background:', accent, ';padding:14px 16px;display:flex;align-items:center;gap:10px;flex-shrink:0}',
      '#_cw_av{width:36px;height:36px;border-radius:50%;background:rgba(255,255,255,.2);display:flex;align-items:center;justify-content:center;font-size:18px;flex-shrink:0;overflow:hidden}',
      '#_cw_av img{width:100%;height:100%;object-fit:cover;border-radius:50%;display:block}',
      '#_cw_hn{color:#fff;font-weight:600;font-size:14px;line-height:1.2}#_cw_hs{color:rgba(255,255,255,.7);font-size:11px;margin-top:2px}',
      '#_cw_ms{flex:1;min-height:0;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px;scroll-behavior:smooth;overscroll-behavior:contain;background:', colors.winBg, '}',
      '#_cw_ms::-webkit-scrollbar{width:3px}#_cw_ms::-webkit-scrollbar-thumb{background:', colors.scrollThumb, ';border-radius:99px}',
      '._m{display:flex;flex-direction:column;max-width:82%;animation:_pop .18s ease}._m.b{align-self:flex-start}._m.u{align-self:flex-end}',
      '@keyframes _pop{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}',
      '._mb{padding:10px 14px;border-radius:', radius, ';font-size:13.5px;line-height:1.6;word-break:break-word;white-space:pre-wrap}',
      '._mb._markdown{white-space:normal}._m.b ._mb{background:', colors.botBg, ';color:', colors.botText, ';border-bottom-left-radius:3px}._m.u ._mb{background:', accent, ';color:#fff;border-bottom-right-radius:3px}',
      '._ml{font-size:10.5px;color:', colors.label, ';margin-bottom:3px;font-weight:500}._m.u ._ml{text-align:right}',
      '._markdown p{margin:0}._markdown p+p{margin-top:9px}._markdown h1,._markdown h2,._markdown h3,._markdown h4,._markdown h5,._markdown h6{font-size:1em;line-height:1.35;margin:9px 0 4px;font-weight:700}._markdown h1:first-child,._markdown h2:first-child,._markdown h3:first-child,._markdown h4:first-child,._markdown h5:first-child,._markdown h6:first-child{margin-top:0}',
      '._markdown ul,._markdown ol{margin:5px 0;padding-left:20px}._markdown li+li{margin-top:3px}._markdown blockquote{border-left:3px solid currentColor;margin:7px 0;padding-left:10px;opacity:.85}',
      '._markdown hr{border:0;border-top:1px solid currentColor;opacity:.35;margin:10px 0}._markdown a{color:inherit;text-decoration:underline}._markdown code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.9em;background:rgba(127,127,127,.2);border-radius:4px;padding:1px 4px}._markdown pre{background:rgba(0,0,0,.22);border-radius:7px;margin:8px 0;padding:9px;overflow-x:auto;white-space:pre-wrap}._markdown pre code{background:none;padding:0;font-size:.85em}',
      '._cta{display:flex;flex-direction:column;gap:6px;margin-top:10px}._cta_btn{display:block;text-align:center;padding:8px 14px;border-radius:', controlRadius, ';background:', accent, ';color:#fff!important;font-weight:600;text-decoration:none!important;transition:opacity .2s}._cta_btn:hover{opacity:.88}',
      '._dots{display:inline-flex;gap:4px;padding:4px 0}._dots span{width:6px;height:6px;border-radius:50%;background:', colors.dotsBg, ';animation:_dt 1.1s infinite ease-in-out}@keyframes _dt{0%,80%,100%{transform:scale(.6);opacity:.5}40%{transform:scale(1);opacity:1}}',
      '#_cw_ia{display:flex;align-items:flex-end;gap:8px;padding:10px 12px;border-top:1px solid ', colors.winBorder, ';flex-shrink:0;background:', colors.winBg, '}',
      '#_cw_i{flex:1;border:1.5px solid ', colors.inputBorder, ';border-radius:', controlRadius, ';padding:8px 12px;font-size:13.5px;resize:none;outline:none;max-height:90px;overflow-y:auto;line-height:1.5;background:', colors.inputBg, ';color:', colors.inputText, ';transition:border-color .2s;font-family:inherit}',
      '#_cw_i:focus{border-color:', accent, '}#_cw_i:disabled{opacity:.45}#_cw_i::placeholder{color:', colors.placeholder, '}',
      '#_cw_s{width:36px;height:36px;border-radius:', controlRadius, ';background:', accent, ';border:none;cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;transition:opacity .2s}#_cw_s:hover:not(:disabled){opacity:.85}#_cw_s:disabled{opacity:.35;cursor:default}',
      '#_cw_s svg{width:15px;height:15px;fill:none;stroke:#fff;stroke-width:2.2;stroke-linecap:round;stroke-linejoin:round}',
      '#_cw_ft{text-align:center;font-size:10px;line-height:1.4;padding:0 0 8px;background:', colors.winBg, ';color:', colors.label, '}#_cw_ft a{color:inherit;text-decoration:none}#_cw_ft a:hover{text-decoration:underline}',
      '#_cw._cw_inline{position:relative;width:100%;z-index:1}',
      '#_cw._cw_inline ._cw_inline_prompt{display:flex;align-items:center;width:100%;background:', colors.botBg, ';border:1px solid ', colors.winBorder, ';border-radius:', radius, ';box-shadow:0 4px 16px rgba(0,0,0,.08);overflow:hidden;transition:border-color .2s,box-shadow .2s}',
      '#_cw._cw_inline ._cw_inline_prompt:focus-within{border-color:', accent, ';box-shadow:0 0 0 3px ', accent, '33,0 4px 16px rgba(0,0,0,.08)}',
      '#_cw_p{display:block;width:100%;min-width:0;height:52px;margin:0;padding:0 16px;border:0;background:transparent;color:', colors.inputText, ';font-family:inherit;font-size:15px;line-height:1.4;outline:none;appearance:none}',
      '#_cw_p::placeholder{color:', colors.placeholder, ';opacity:1}#_cw_p::-webkit-search-cancel-button{appearance:none}',
      '#_cw._cw_inline #_cw_w{position:relative;right:auto;bottom:auto;left:auto;width:100%;height:0;max-height:0;background:', colors.winBg, ';border:1px solid ', colors.winBorder, ';border-radius:', radius, ';box-shadow:', colors.winShadow, ';opacity:0;pointer-events:none;transform:translateY(-8px) scale(.99);transition:opacity .22s,transform .22s,max-height .3s,height .3s,margin-top .3s}',
      '#_cw._cw_inline.open #_cw_w{height:520px;max-height:min(640px,calc(100vh - 32px));margin-top:12px;opacity:1;pointer-events:all;transform:none}',
      '#_cw_c{width:30px;height:30px;margin-left:auto;border:0;border-radius:50%;background:rgba(255,255,255,.16);color:#fff;display:flex;align-items:center;justify-content:center;cursor:pointer;flex-shrink:0;transition:background .2s}',
      '#_cw_c:hover{background:rgba(255,255,255,.28)}#_cw_c svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round}',
      '@media(max-width:420px){#_cw_w{right:0;left:0;bottom:0;width:100%;height:75vh;border-radius:20px 20px 0 0}#_cw_b{bottom:16px;right:16px}#_cw._cw_inline.open #_cw_w{height:min(75vh,640px);max-height:calc(100vh - 24px)}}'
    ].join('');
  }

  function injectStyles(colors, accent, layout) {
    var style = document.getElementById(STYLE_ID);
    if (!style) {
      style = document.createElement('style');
      style.id = STYLE_ID;
      document.head.appendChild(style);
    }
    style.textContent = buildCss(colors, accent, layout);
  }

  function safeMarkdownUrl(value) {
    try {
      var url = new URL(value, document.baseURI);
      return ['http:', 'https:', 'mailto:'].indexOf(url.protocol) !== -1 ? url.href : null;
    } catch (error) {
      return null;
    }
  }

  function attributedLinkUrl(value) {
    try {
      var url = new URL(value, document.baseURI);
      if (url.protocol !== 'http:' && url.protocol !== 'https:') return value;
      if (!url.searchParams.has('utm_source')) url.searchParams.set('utm_source', 'knotbase');
      if (!url.searchParams.has('utm_medium')) url.searchParams.set('utm_medium', 'widget');
      if (!url.searchParams.has('utm_campaign')) url.searchParams.set('utm_campaign', 'assistant_referral');
      return url.href;
    } catch (error) {
      return value;
    }
  }

  function appendInlineMarkdown(parent, value) {
    var pattern = /(`+)([\s\S]*?)\1|\[([^\]]+)\]\((\S+?)(?:\s+["'].*?["'])?\)|((?:\*\*|__)(?=\S))([\s\S]*?\S)\5|((?:~~)(?=\S))([\s\S]*?\S)\7|((?:\*|_)(?=\S))([\s\S]*?\S)\9/g;
    var lastIndex = 0;
    var match;

    while ((match = pattern.exec(value))) {
      if (match.index > lastIndex) parent.appendChild(document.createTextNode(value.slice(lastIndex, match.index)));

      if (match[1]) {
        var code = document.createElement('code');
        code.textContent = match[2].replace(/\s+/g, ' ').trim();
        parent.appendChild(code);
      } else if (match[3]) {
        var href = safeMarkdownUrl(match[4]);
        if (!href) {
          parent.appendChild(document.createTextNode(match[0]));
        } else {
          var link = document.createElement('a');
          link.href = attributedLinkUrl(href);
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          appendInlineMarkdown(link, match[3]);
          parent.appendChild(link);
        }
      } else {
        var tag = match[5] ? 'strong' : match[7] ? 'del' : match[9] ? 'em' : null;
        var content = match[5] ? match[6] : match[7] ? match[8] : match[9] ? match[10] : match[0];
        var inline = document.createElement(tag || 'span');
        if (tag) appendInlineMarkdown(inline, content);
        else inline.textContent = content;
        parent.appendChild(inline);
      }
      lastIndex = pattern.lastIndex;
    }

    if (lastIndex < value.length) parent.appendChild(document.createTextNode(value.slice(lastIndex)));
  }

  function appendMarkdownLine(parent, line) {
    appendInlineMarkdown(parent, line.replace(/  $/, ''));
  }

  function renderMarkdown(parent, source) {
    parent.textContent = '';
    parent.classList.add('_markdown');
    var lines = String(source || '').replace(/\r\n?/g, '\n').split('\n');
    var index = 0;

    while (index < lines.length) {
      var line = lines[index];
      if (!line.trim()) {
        index += 1;
        continue;
      }

      var fence = line.match(/^\s*(```+|~~~+)\s*([\w+-]*)\s*$/);
      if (fence) {
        var codeLines = [];
        var closing = new RegExp('^\\s*' + fence[1][0] + '{' + fence[1].length + ',}\\s*$');
        index += 1;
        while (index < lines.length && !closing.test(lines[index])) codeLines.push(lines[index++]);
        if (index < lines.length) index += 1;
        var pre = document.createElement('pre');
        var codeBlock = document.createElement('code');
        if (fence[2]) codeBlock.className = 'language-' + fence[2];
        codeBlock.textContent = codeLines.join('\n');
        pre.appendChild(codeBlock);
        parent.appendChild(pre);
        continue;
      }

      var heading = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/);
      if (heading) {
        var headingElement = document.createElement('h' + heading[1].length);
        appendMarkdownLine(headingElement, heading[2]);
        parent.appendChild(headingElement);
        index += 1;
        continue;
      }

      if (/^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line)) {
        parent.appendChild(document.createElement('hr'));
        index += 1;
        continue;
      }

      var list = line.match(/^\s{0,3}([-+*]|\d+[.)])\s+(.+)$/);
      if (list) {
        var ordered = /^\d/.test(list[1]);
        var listElement = document.createElement(ordered ? 'ol' : 'ul');
        if (ordered && !/^1[.)]$/.test(list[1])) listElement.start = parseInt(list[1], 10);
        while (index < lines.length) {
          var item = lines[index].match(/^\s{0,3}([-+*]|\d+[.)])\s+(.+)$/);
          if (!item || /^\d/.test(item[1]) !== ordered) break;
          var listItem = document.createElement('li');
          appendMarkdownLine(listItem, item[2]);
          listElement.appendChild(listItem);
          index += 1;
        }
        parent.appendChild(listElement);
        continue;
      }

      if (/^\s{0,3}>/.test(line)) {
        var quote = document.createElement('blockquote');
        while (index < lines.length && /^\s{0,3}>/.test(lines[index])) {
          if (quote.childNodes.length) quote.appendChild(document.createElement('br'));
          appendMarkdownLine(quote, lines[index].replace(/^\s{0,3}>\s?/, ''));
          index += 1;
        }
        parent.appendChild(quote);
        continue;
      }

      var paragraph = [];
      while (index < lines.length && lines[index].trim()
        && !/^\s*(```+|~~~+)/.test(lines[index])
        && !/^\s{0,3}#{1,6}\s+/.test(lines[index])
        && !/^\s{0,3}(?:[-+*]|\d+[.)])\s+/.test(lines[index])
        && !/^\s{0,3}>/.test(lines[index])
        && !/^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(lines[index])) {
        paragraph.push(lines[index++].replace(/  $/, ''));
      }
      var paragraphElement = document.createElement('p');
      paragraph.forEach(function (paragraphLine, lineIndex) {
        if (lineIndex) paragraphElement.appendChild(document.createElement('br'));
        appendInlineMarkdown(paragraphElement, paragraphLine);
      });
      parent.appendChild(paragraphElement);
    }

    promoteLinksToCtaButtons(parent);
  }

  function promoteLinksToCtaButtons(parent) {
    var links = Array.prototype.slice.call(parent.querySelectorAll('a[href]'));
    if (!links.length) return;
    var cta = document.createElement('div');
    cta.className = '_cta';
    var emptiedParagraphs = [];
    links.forEach(function (link) {
      var paragraph = link.closest('p');
      link.parentNode.replaceChild(document.createTextNode(link.textContent), link);
      link.className = '_cta_btn';
      cta.appendChild(link);
      if (paragraph && emptiedParagraphs.indexOf(paragraph) === -1) emptiedParagraphs.push(paragraph);
    });
    emptiedParagraphs.forEach(function (paragraph) {
      if (!paragraph.textContent.trim() && parent.contains(paragraph)) parent.removeChild(paragraph);
    });
    parent.appendChild(cta);
  }

  function resolveAssetUrl(value) {
    if (!value) return '';
    try { return new URL(value, publicOrigin + '/').href; } catch (error) { return value; }
  }

  function cacheBustAsset(url, endpoint) {
    if (!url || url.indexOf(endpoint) === -1 || url.indexOf('?') !== -1) return url;
    return url + '?v=' + Date.now();
  }

  function createWidget(isInline) {
    var root = document.createElement('div');
    root.id = ROOT_ID;
    if (isInline) root.className = '_cw_inline';
    var inlinePrompt = isInline ? [
      '<div id="_cw_prompt" class="_cw_inline_prompt">',
      '  <input id="_cw_p" type="search" aria-label="Ask the assistant" placeholder="Ask anything…" autocomplete="off">',
      '</div>'
    ].join('') : '';
    var closeButton = isInline ? '<button id="_cw_c" type="button" aria-label="Close chat" title="Close chat">' + CLOSE_ICON + '</button>' : '';
    root.innerHTML = [
      inlinePrompt,
      isInline ? '' : '<button id="_cw_b" type="button" aria-label="Open chat">' + CHAT_ICON + '</button>',
      '<div id="_cw_w">',
      '  <div id="_cw_h">',
      '    <div id="_cw_av">', ROBOT, '</div>',
      '    <div id="_cw_hn_wrap" style="flex:1"><div id="_cw_hn"></div><div id="_cw_hs">● Online</div></div>',
      closeButton,
      '  </div>',
      '  <div id="_cw_ms"></div>',
      '  <div id="_cw_ia">',
      '    <textarea id="_cw_i" aria-label="Message" placeholder="Type a message…" rows="1" disabled></textarea>',
      '    <button id="_cw_s" type="button" aria-label="Send message" title="Send" disabled>', SEND_ICON, '</button>',
      '  </div>',
      '  <div id="_cw_ft"><a href="https://github.com/datenwissenschaften/knotbase" target="_blank" rel="noopener noreferrer">Powered by Knotbase</a></div>',
      '</div>'
    ].join('');
    return {
      root: root,
      bubble: root.querySelector('#_cw_b'),
      prompt: root.querySelector('#_cw_prompt'),
      promptInput: root.querySelector('#_cw_p'),
      close: root.querySelector('#_cw_c'),
      window: root.querySelector('#_cw_w'),
      avatar: root.querySelector('#_cw_av'),
      name: root.querySelector('#_cw_hn'),
      input: root.querySelector('#_cw_i'),
      send: root.querySelector('#_cw_s'),
      messages: root.querySelector('#_cw_ms')
    };
  }

  function setImage(container, source, fallback) {
    container.textContent = '';
    container.style.background = source ? 'transparent' : '';
    if (!source) {
      container.textContent = fallback;
      return;
    }
    var image = document.createElement('img');
    image.src = source;
    image.alt = '';
    image.onerror = function () {
      container.textContent = fallback;
      container.style.background = '';
    };
    container.appendChild(image);
  }

  function setWidgetIcon(button, source) {
    if (!button) return;
    button.textContent = '';
    if (!source) {
      button.innerHTML = CHAT_ICON;
      return;
    }
    var image = document.createElement('img');
    image.src = cacheBustAsset(source, '/api/public/widget-icon/');
    image.alt = '';
    image.onerror = function () { button.innerHTML = CHAT_ICON; };
    button.appendChild(image);
  }

  function findInlineContainer() {
    try { return document.querySelector(config.container || '#knotbase-chat'); } catch (error) { return null; }
  }

  function start() {
    if (!document.body || document.getElementById(ROOT_ID)) return;

    var isInline = config.mode === 'inline';
    var mount = document.body;
    if (isInline) {
      mount = findInlineContainer();
      if (!mount) {
        if (!inlineMountObserver && window.MutationObserver) {
          inlineMountObserver = new MutationObserver(function () {
            if (!findInlineContainer()) return;
            inlineMountObserver.disconnect();
            inlineMountObserver = null;
            start();
          });
          inlineMountObserver.observe(document.body, { childList: true, subtree: true });
        }
        return;
      }
    }

    var siteStyle = detectSiteStyle();
    var state = {
      accent: siteStyle.accent,
      botName: detectSiteName(),
      avatar: resolveAssetUrl(config.avatar || ''),
      widgetIcon: resolveAssetUrl(config.widgetIcon || ''),
      layout: siteStyle,
      colors: siteStyle.colors
    };
    var refs = createWidget(isInline);
    mount.appendChild(refs.root);
    trackWidgetEvent('visitor');
    var opened = false;
    var initialized = false;
    var ready = false;
    var waiting = false;

    injectStyles(state.colors, state.accent, state.layout);

    function scrollToBottom() {
      refs.messages.scrollTop = refs.messages.scrollHeight;
    }

    function messageText(bubble) {
      return bubble && bubble.dataset.rawText !== undefined ? bubble.dataset.rawText : (bubble ? bubble.textContent : '');
    }

    function setMessageText(message, text) {
      var bubble = message && message.querySelector('._mb');
      if (!bubble) return;
      var value = String(text == null ? '' : text);
      bubble.dataset.rawText = value;
      if (message.classList.contains('b')) renderMarkdown(bubble, value);
      else {
        bubble.classList.remove('_markdown');
        bubble.textContent = value;
      }
    }

    function appendMessageText(message, text) {
      var bubble = message && message.querySelector('._mb');
      setMessageText(message, messageText(bubble) + String(text || ''));
    }

    function createMessage(who, text) {
      var message = document.createElement('div');
      message.className = '_m ' + (who === 'bot' ? 'b' : 'u');
      var label = document.createElement('div');
      label.className = '_ml';
      label.textContent = who === 'bot' ? state.botName : 'You';
      var bubble = document.createElement('div');
      bubble.className = '_mb';
      message.appendChild(label);
      message.appendChild(bubble);
      if (text !== undefined) setMessageText(message, text);
      return message;
    }

    function addMessage(who, text) {
      var message = createMessage(who, text);
      refs.messages.appendChild(message);
      scrollToBottom();
      saveHistory();
      return message;
    }

    function trackCtaDisplayed(message) {
      if (!message || message.dataset.ctaTracked) return;
      var links = Array.prototype.slice.call(message.querySelectorAll('a[href]'));
      if (!links.length) return;
      message.dataset.ctaTracked = '1';
      links.forEach(function (link) {
        trackWidgetEvent('cta_displayed', {
          label: (link.textContent || '').trim() || link.hostname,
          targetUrl: link.href
        });
      });
    }

    function getStoredMessages() {
      return Array.prototype.slice.call(refs.messages.querySelectorAll('._m'))
        .filter(function (message) { return message.id !== TYPING_ID; })
        .map(function (message) {
          return {
            who: message.classList.contains('u') ? 'user' : 'bot',
            text: messageText(message.querySelector('._mb'))
          };
        });
    }

    function saveHistory() {
      if (!storageKeys.messages) return;
      var messages = getStoredMessages();
      writeJson(storageKeys.messages, messages);
      if (messages.length) {
        try { localStorage.setItem(storageKeys.greeted, '1'); } catch (error) {}
      }
    }

    function getConversationHistory() {
      return getStoredMessages()
        .map(function (message) {
          return {
            role: message.who === 'user' ? 'user' : 'assistant',
            content: message.text.trim()
          };
        })
        .filter(function (message) { return message.content; })
        .slice(-10);
    }

    function renderMessages(messages) {
      refs.messages.textContent = '';
      messages.forEach(function (message) {
        refs.messages.appendChild(createMessage(message.who === 'user' ? 'user' : 'bot', message.text || ''));
      });
      scrollToBottom();
    }

    function loadHistory() {
      var messages = readJson(storageKeys.messages, []);
      if (!Array.isArray(messages) || !messages.length) return false;
      renderMessages(messages);
      return true;
    }

    function setInputEnabled(enabled) {
      refs.input.disabled = !enabled;
      refs.send.disabled = !enabled;
      if (enabled) refs.input.focus();
    }

    function setOpen(value) {
      opened = value;
      refs.window.classList.toggle('open', opened);
      refs.root.classList.toggle('open', opened);
      if (refs.prompt) refs.prompt.hidden = opened;
      if (refs.bubble) {
        refs.bubble.classList.toggle('open', opened);
        refs.bubble.setAttribute('aria-label', opened ? 'Close chat' : 'Open chat');
      }
      if (opened && refs.promptInput) refs.input.value = refs.promptInput.value;
      if (!opened && refs.promptInput) refs.promptInput.value = refs.input.value;
      if (opened && !initialized) boot();
      if (opened && ready) refs.input.focus();
    }

    function boot() {
      if (initialized) return;
      initialized = true;
      ready = true;
      setInputEnabled(true);
      startHumanMessagePolling();
      if (loadHistory()) return;
      try {
        if (storageKeys.greeted && localStorage.getItem(storageKeys.greeted)) return;
      } catch (error) {}
      if (refs.messages.querySelector('._m')) return;
      if (!chatUrl) {
        addMessage('bot', 'This assistant is not configured with a server chat URL yet.');
        return;
      }
      waiting = true;
      setInputEnabled(false);
      addTyping();
      requestChat('', [], { welcome: true }).catch(showChatError).finally(function () {
        removeTyping();
        waiting = false;
        setInputEnabled(true);
        saveHistory();
      });
    }

    function addTyping() {
      if (document.getElementById(TYPING_ID)) return;
      var message = createMessage('bot');
      message.id = TYPING_ID;
      message.querySelector('._mb').innerHTML = '<div class="_dots"><span></span><span></span><span></span></div>';
      refs.messages.appendChild(message);
      scrollToBottom();
    }

    function removeTyping() {
      var typing = document.getElementById(TYPING_ID);
      if (typing) typing.remove();
    }

    function handleSseLine(line, answer) {
      line = line.replace(/\r$/, '');
      if (line.indexOf('data:') !== 0) return false;
      var value = line.slice(5).trim();
      if (!value || value === '[DONE]') return false;
      try {
        var payload = JSON.parse(value);
        if (payload.token) {
          appendMessageText(answer, payload.token);
          scrollToBottom();
          return true;
        }
        if (payload.error) {
          appendMessageText(answer, payload.error);
          scrollToBottom();
          return true;
        }
        if (payload.takeover) {
          answer.remove();
          return true;
        }
      } catch (error) {
        console.warn('[chatbot-widget] Invalid SSE event', error);
      }
      return false;
    }

    function humanMessageCursor() {
      if (!storageKeys.humanCursor) return '';
      try { return localStorage.getItem(storageKeys.humanCursor) || ''; } catch (error) { return ''; }
    }

    function saveHumanMessageCursor(value) {
      if (!storageKeys.humanCursor || !value) return;
      try { localStorage.setItem(storageKeys.humanCursor, value); } catch (error) {}
    }

    async function pollHumanMessages() {
      if (!botId || !visitorId) return;
      var url = toPublicUrl('/api/public/chat/' + encodeURIComponent(botId) + '/human-messages');
      var cursor = humanMessageCursor();
      var params = '?visitorId=' + encodeURIComponent(visitorId) + (cursor ? '&after=' + encodeURIComponent(cursor) : '');
      try {
        var response = await fetch(url + params, { cache: 'no-store' });
        if (!response.ok) return;
        var payload = await response.json();
        var messages = Array.isArray(payload.messages) ? payload.messages : [];
        messages.forEach(function (message) {
          if (!message || !message.content) return;
          var rendered = addMessage('bot', String(message.content));
          trackCtaDisplayed(rendered);
          if (message.createdAt) saveHumanMessageCursor(message.createdAt);
        });
        if (messages.length) saveHistory();
      } catch (error) {
        // Polling is best-effort; the next interval retries without disrupting the visitor.
      }
    }

    function startHumanMessagePolling() {
      if (humanPollTimer || !botId) return;
      void pollHumanMessages();
      humanPollTimer = setInterval(pollHumanMessages, 3000);
    }

    function consumeSseText(text, answer) {
      var sawResponse = false;
      String(text || '').split(/\r?\n/).forEach(function (line) {
        if (handleSseLine(line, answer)) sawResponse = true;
      });
      return sawResponse;
    }

    async function consumeSseStream(response, answer) {
      var reader = response.body.getReader();
      var decoder = new TextDecoder();
      var buffer = '';
      var sawResponse = false;

      while (true) {
        var result;
        try {
          result = await reader.read();
        } catch (error) {
          console.warn('[chatbot-widget] Stream read error', error);
          if (!sawResponse) throw error;
          break;
        }
        if (result.done) break;
        buffer += decoder.decode(result.value, { stream: true });
        var lines = buffer.split(/\r?\n/);
        buffer = lines.pop() || '';
        lines.forEach(function (line) {
          if (handleSseLine(line, answer)) sawResponse = true;
        });
      }

      buffer += decoder.decode();
      if (buffer && consumeSseText(buffer, answer)) sawResponse = true;
      return sawResponse;
    }

    async function handleChatResponse(response) {
      if (!response.ok) throw new Error('Chat HTTP ' + response.status);
      if (!response.body) throw new Error('No response body');
      if (response.body.locked) {
        var locked = new Error('ReadableStream locked - old service worker');
        locked.code = 'STREAM_LOCKED';
        throw locked;
      }

      var answer = addMessage('bot', '');
      var sawResponse;
      try {
        sawResponse = await consumeSseStream(response, answer);
      } catch (error) {
        try {
          sawResponse = consumeSseText(await response.text(), answer);
        } catch (fallbackError) {
          throw error;
        }
      }
      if (!sawResponse) setMessageText(answer, 'No response from server.');
      trackCtaDisplayed(answer);
      return answer;
    }

    function fetchChat(url, message, history, options) {
      var payload = { message: message, history: history, visitorId: visitorId };
      if (options && options.welcome) payload.welcome = true;
      return fetch(url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Cache-Control': 'no-cache',
          'Pragma': 'no-cache',
          'X-Visitor-Id': visitorId
        },
        body: JSON.stringify(payload),
        cache: 'no-store'
      }).then(handleChatResponse);
    }

    function unregisterServiceWorkers() {
      if (!navigator.serviceWorker || !navigator.serviceWorker.controller) return Promise.resolve();
      return navigator.serviceWorker.getRegistrations().then(function (registrations) {
        return Promise.all(registrations.map(function (registration) {
          return registration.unregister();
        }));
      });
    }

    function isStreamLocked(error) {
      return Boolean(error && (error.code === 'STREAM_LOCKED' || /locked|getReader/i.test(error.message || '')));
    }

    function withCacheBust(url) {
      try {
        var next = new URL(url, document.baseURI);
        next.searchParams.set('sw_bypass', Date.now());
        return next.href;
      } catch (error) {
        return url + (url.indexOf('?') === -1 ? '?' : '&') + 'sw_bypass=' + Date.now();
      }
    }

    async function requestChat(message, history, options) {
      var fallbackUrl = botId ? toPublicUrl('/api/public/chat/' + encodeURIComponent(botId)) : null;
      var primaryError;
      try {
        return await fetchChat(chatUrl, message, history, options);
      } catch (error) {
        primaryError = error;
        if (isStreamLocked(error) && navigator.serviceWorker && navigator.serviceWorker.controller) {
          console.warn('[chatbot-widget] Retrying after removing an old service worker');
          await unregisterServiceWorkers();
          try {
            return await fetchChat(withCacheBust(chatUrl), message, history, options);
          } catch (retryError) {
            primaryError = retryError;
          }
        }
      }
      if (fallbackUrl && fallbackUrl !== chatUrl) {
        console.warn('[chatbot-widget] Primary chat URL failed; trying widget origin', primaryError);
        return fetchChat(fallbackUrl, message, history, options);
      }
      throw primaryError;
    }

    function showChatError(error) {
      removeTyping();
      var detail = error && error.message ? error.message : 'unknown';
      var message = /Failed to fetch/i.test(detail)
        ? 'Cannot reach the assistant (' + chatUrl + '). If you copied the embed from localhost, use your site\'s public URL instead.'
        : 'Sorry, I could not process that question right now. (' + detail + ')';
      var botMessages = Array.prototype.slice.call(refs.messages.querySelectorAll('._m.b'));
      var last = botMessages[botMessages.length - 1];
      if (last && !messageText(last.querySelector('._mb')).trim()) setMessageText(last, message);
      else addMessage('bot', message);
    }

    async function sendMessage() {
      var message = refs.input.value.trim();
      if (!message || !ready || waiting) return;

      waiting = true;
      refs.input.value = '';
      refs.input.style.height = 'auto';
      setInputEnabled(false);
      var history = getConversationHistory();
      addMessage('user', message);

      if (!chatUrl) {
        addMessage('bot', 'This assistant is not configured with a server chat URL yet.');
        waiting = false;
        setInputEnabled(true);
        return;
      }

      addTyping();
      try {
        await requestChat(message, history);
      } catch (error) {
        console.error('[chatbot-widget] Server chat failed:', error);
        showChatError(error);
      } finally {
        removeTyping();
        waiting = false;
        setInputEnabled(true);
        saveHistory();
      }
    }

    function applyAppearance(data) {
      if (!data) return;
      var nextLayout = scrapedSiteStyle(data.layout, state.layout);
      var next = {
        botName: data.botName || data.name || state.botName,
        avatar: data.avatar === undefined ? state.avatar : resolveAssetUrl(data.avatar),
        widgetIcon: data.widgetIcon === undefined ? state.widgetIcon : resolveAssetUrl(data.widgetIcon)
      };
      var changed = ['botName', 'avatar', 'widgetIcon'].some(function (key) {
        return state[key] !== next[key];
      });
      var layoutChanged = nextLayout && ['accent', 'fontFamily', 'radius', 'background', 'text'].some(function (key) {
        return state.layout[key] !== nextLayout[key];
      });
      if (!changed && !layoutChanged) return;

      Object.keys(next).forEach(function (key) { state[key] = next[key]; });
      if (nextLayout) {
        state.layout = nextLayout;
        state.accent = nextLayout.accent;
        state.colors = nextLayout.colors;
        injectStyles(state.colors, state.accent, state.layout);
      }
      refs.name.textContent = state.botName;
      setImage(refs.avatar, state.avatar && cacheBustAsset(state.avatar, '/api/public/avatar/'), ROBOT);
      setWidgetIcon(refs.bubble, state.widgetIcon);
      Array.prototype.slice.call(refs.messages.querySelectorAll('._m.b ._ml')).forEach(function (label) {
        label.textContent = state.botName;
      });

    }

    function fetchAppearance() {
      if (!botId) return;
      var url = toPublicUrl('/api/public/appearance/' + encodeURIComponent(botId));
      fetch(url, { cache: 'no-store' })
        .then(function (response) { return response.ok ? response.json() : null; })
        .then(applyAppearance)
        .catch(function () {});
    }

    if (refs.bubble) refs.bubble.addEventListener('click', function () { setOpen(!opened); });
    if (refs.close) refs.close.addEventListener('click', function () { setOpen(false); });
    if (refs.promptInput) {
      refs.promptInput.addEventListener('focus', function () { if (!opened) setOpen(true); });
      refs.promptInput.addEventListener('input', function () { refs.input.value = refs.promptInput.value; });
      refs.promptInput.addEventListener('keydown', function (event) {
        if (event.key === 'Enter') {
          event.preventDefault();
          setOpen(true);
        }
      });
    }
    if (refs.prompt) refs.prompt.addEventListener('click', function () { if (!opened) setOpen(true); });
    refs.send.addEventListener('click', sendMessage);
    refs.input.addEventListener('keydown', function (event) {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
      }
    });
    refs.input.addEventListener('input', function () {
      refs.input.style.height = 'auto';
      refs.input.style.height = Math.min(refs.input.scrollHeight, 90) + 'px';
      if (refs.promptInput) refs.promptInput.value = refs.input.value;
    });
    refs.messages.addEventListener('click', function (event) {
      var target = event.target;
      var link = target && target.closest ? target.closest('a[href]') : null;
      if (link && link.closest('._m.b')) {
        trackWidgetEvent('cta_clicked', {
          label: (link.textContent || '').trim() || link.hostname,
          targetUrl: link.href
        });
      }
    });
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && opened) setOpen(false);
    });

    refs.name.textContent = state.botName;
    setImage(refs.avatar, state.avatar && cacheBustAsset(state.avatar, '/api/public/avatar/'), ROBOT);
    setWidgetIcon(refs.bubble, state.widgetIcon);
    fetchAppearance();
    window.setInterval(fetchAppearance, 15000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, { once: true });
  else start();
}());
