// Usage: node build.js <outdir> [role] [company] [regions]
// Builds "Resume-Suman Nanda.docx" and "Cover Letter-Suman Nanda.docx" from the 9 Dec 2026 files.
const fs = require('fs');
const path = require('path');
const { Document, Packer, Paragraph, TextRun, AlignmentType, LevelFormat, BorderStyle, TabStopType,
  ExternalHyperlink, ShadingType } = require('docx');

const out = process.argv[2] || 'out';
const ROLE = process.argv[3] || 'Head of Partner & Alliances, India';
const CO = process.argv[4] || '';
const REGIONS = process.argv[5] || '';
fs.mkdirSync(out, { recursive: true });

const FONT = 'Calibri';
const NAVY = '1F3864';
const TEAL = '2E75B6';
const GREY = '595959';
const SZ = 21; // 10.5 pt
const W = 10466; // A4 text width at 0.7 in margins (11906 - 2*720)

const r = (t, o = {}) => new TextRun({ text: t, font: o.font || FONT, size: o.size || SZ, bold: o.bold, italics: o.italics, color: o.color });
const P = (children, o = {}) => new Paragraph({ children, alignment: o.align,
  spacing: { before: o.before || 0, after: o.after == null ? 60 : o.after, line: o.line || 259 },
  tabStops: o.tabs, border: o.border, shading: o.shading, keepNext: o.keepNext, keepLines: o.keepLines });
const H = (t) => new Paragraph({ children: [r(t, { bold: true, color: NAVY, size: 22 })],
  spacing: { before: 200, after: 80 }, keepNext: true,
  border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: TEAL, space: 2 } } });
const B = (lead, rest, o = {}) => new Paragraph({ numbering: { reference: 'b', level: 0 },
  spacing: { after: 30, line: 259 }, keepLines: true, tabStops: o.tabs,
  children: lead ? [r(lead, { bold: true, color: o.leadColor }), r(rest)] : [r(rest)] });
const numbering = { config: [{ reference: 'b', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•',
  alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 300, hanging: 220 } } } }] }] };
const page = { size: { width: 11906, height: 16838 }, margin: { top: 720, bottom: 720, left: 720, right: 720 } };
const styles = { default: { document: { run: { font: FONT, size: SZ } } } };

const link = (text, url) => new ExternalHyperlink({ link: url, children: [new TextRun({ text, font: FONT, size: 19, color: TEAL, underline: {} })] });

// Split "25% wider pursuit coverage: recruited ..." into a bold lead and the rest.
const split = (s) => { const i = s.indexOf(': '); return i > 0 && i < 60 ? [s.slice(0, i + 1) + ' ', s.slice(i + 2)] : ['', s]; };

function role(dates, co, title, fig, bullets) {
  return [
    P([r(co, { bold: true, size: 22, color: NAVY }), r('  ·  ' + title, { bold: true, size: 22 }), r('\t' + dates, { bold: true, color: GREY })],
      { before: 140, after: 10, keepNext: true, tabs: [{ type: TabStopType.RIGHT, position: W }] }),
    P([r('Commercial figure: ' + fig, { italics: true, color: GREY })], { after: 40, keepNext: true }),
    ...bullets.map(b => { const [l, t] = split(b); return B(l, t); }),
  ];
}

const resume = [
  P([r('SUMAN SAURABH NANDA', { bold: true, size: 40, color: NAVY })], { after: 40 }),
  P([r('sumansaurabh.nanda@yahoo.in / ssn.sonu13@gmail.com  ·  +91 74068 13268 / +91 78924 64752  ·  ', { size: 19, color: GREY }),
     link('LinkedIn', 'https://www.linkedin.com/in/sumansaurabhnanda/')], { after: 140 }),
  P([r('15+ YEARS ENTERPRISE GTM', { bold: true, size: 18, color: NAVY }), r('   |   ', { size: 18, color: TEAL }),
     r('30% PARTNER PIPELINE', { bold: true, size: 18, color: NAVY }), r('   |   ', { size: 18, color: TEAL }),
     r('40% POCs TO PROPOSAL', { bold: true, size: 18, color: NAVY }), r('   |   ', { size: 18, color: TEAL }),
     r('98% CLIENT RETENTION', { bold: true, size: 18, color: NAVY }), r('   |   ', { size: 18, color: TEAL }),
     r('30% RFP WIN RATE', { bold: true, size: 18, color: NAVY })],
    { align: AlignmentType.CENTER, after: 60, shading: { type: ShadingType.CLEAR, color: 'auto', fill: 'EAF1FB' },
      border: { top: { style: BorderStyle.SINGLE, size: 6, color: TEAL, space: 4 }, bottom: { style: BorderStyle.SINGLE, size: 6, color: TEAL, space: 4 } } }),

  H('PROFESSIONAL EXPERIENCE'),
  ...role('Apr 2026 - Present', 'Wibu-Systems AG', 'Sales Director, South India & Partner Ecosystem', 'US$5 million', [
    '25% wider pursuit coverage: recruited distributors & integrators, with partners contributing about 20% of pipeline.',
    '15% better forecast accuracy: qualified enterprise & partner pursuits through MEDDPICC and CRM reviews.',
    '40% of licensing POCs became proposals: led OEM evaluations, ROI/TCO cases & technical-commercial alignment.',
    '60% active GCC deals engaged CXOs: positioned software licensing, protection, monetization value.']),
  ...role('Aug 2024 - Apr 2026', 'RWS Group', 'Director, Business Development, Sales & Partnership', 'US$3 million', [
    '30% lower client churn and 20% expansion growth: led account planning, renewals and CXO engagement.',
    '20% less deal slippage: coached five BDMs through Salesforce KPIs, deal reviews and forecasting.',
    '25% qualified-opportunity win rate: led executive discovery, proposals and complex commercial negotiations.',
    '15% key-account revenue growth: expanded engagements with Zoho, Google India, Microsoft India and Samsung.',
    '100% target achievement: originated AI/data, cloud pursuits with presales & consulting teams.']),
  ...role('Dec 2017 - Aug 2024', 'CPM International Pvt. Ltd.', 'Senior Manager, Sales & BD | Client: Intel Corporation', 'US$2 million', [
    '30% partner-sourced pipeline: built Intel AI Builders technology alliances and repeatable co-selling playbooks.',
    '30% higher cloud/analytics wallet share: expanded technical and commercial opportunities in enterprise accounts.',
    '90%+ average team quota attainment: led four Account Executives and a multi-million-dollar order book.',
    '20% quarterly revenue growth: managed renewals, upselling and senior executive account relationships.',
    '90%+ account retention: served Tech Mahindra, Bosch India, Walmart India and Target India accounts.']),
  ...role('Sep 2011 - Dec 2017', 'iDivyam Software Services Pvt. Ltd.', 'Senior Growth Manager', 'US$1 million', [
    '35% of annual revenue from new clients: owned GTM and P&L for cloud, applications, managed services & staffing.',
    '30% RFP/RFQ win rate: led deal scoping, pricing, service proposals and SOW/MSA negotiations.',
    '98% client retention and 18-20% annual growth: expanded existing accounts through cross-selling & upselling.']),

  H('STRATEGIC ALLIANCES EXPERTISE'),
  B('Partner strategy: ', 'Partner recruitment, alliance development, joint go-to-market, co-selling, enablement and partner-sourced pipeline.', { leadColor: NAVY }),
  B('Sales execution: ', 'Executive engagement, account planning, customer expansion, forecasting, MEDDPICC and SOW/MSA negotiations.', { leadColor: NAVY }),
  B('Sector & platform: ', 'Enterprise software, AI/data, cloud, managed services and software licensing. BFSI market exposure.', { leadColor: NAVY }),
  B('Regions: ', 'India, APAC, US and EMEA.', { leadColor: NAVY }),

  H('TOOLS'),
  B('CRM: ', 'Salesforce, Zoho CRM, HubSpot', { leadColor: NAVY }),
  B('Prospecting: ', 'LinkedIn Sales Navigator, ZoomInfo, Apollo.io, Crunchbase', { leadColor: NAVY }),
  B('Analytics: ', 'Power BI, Advanced Excel, Microsoft 365', { leadColor: NAVY }),

  H('EDUCATION & RECOGNITION'),
  B('Education: ', 'B. Tech, Electronics & Telecommunication | Konark Institute of Science & Technology, BPUT', { leadColor: NAVY }),
  B('Recognition: ', 'Intel AI Builders Hall of Fame Award', { leadColor: NAVY }),
];

// Cover letter: text of the 9 Dec letter. Only the role, employer and region phrases change per application.
const coName = CO ? CO : 'your company';
const coPoss = CO ? CO + '’s' : 'your';
const regionPart = REGIONS ? ' across ' + REGIONS : '';
const CP = (t, o = {}) => P([r(t, { size: 22 })], { after: o.after == null ? 200 : o.after, line: 276 });
const cover = [
  P([r('SUMAN SAURABH NANDA', { bold: true, size: 40, color: NAVY })], { after: 40 }),
  P([r('Bengaluru, India  ·  +91 74068 13268  ·  ', { size: 19, color: GREY }), link('sumansaurabh.nanda@yahoo.in', 'mailto:sumansaurabh.nanda@yahoo.in')],
    { after: 360, border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: TEAL, space: 6 } } }),
  CP('9 December 2026', { after: 280 }),
  CP('Dear Hiring Team,'),
  CP('I’m applying for the ' + ROLE + ' role' + (CO ? ' at ' + CO : '') + '. I bring 15+ years in enterprise sales across software, cloud and managed services.'),
  CP('I currently lead the South India partner ecosystem at Wibu-Systems, where I have recruited distributors and integrators. Earlier, during my Intel assignment through CPM International, I built Intel AI Builders alliances and co-selling playbooks that generated 30% of the pipeline through partners.'),
  CP('This role appeals to me because it connects partner relationships with sales execution and customer growth' + regionPart + '. I would welcome a conversation about how my experience could support ' + coPoss + (/partner|alliance/i.test(ROLE) ? ' partner' : '') + ' business.'),
  CP('Kind regards,', { after: 360 }),
  P([r('Suman Saurabh Nanda', { bold: true, size: 22, color: NAVY })]),
];

const mk = (children) => new Document({ styles, numbering, creator: 'Suman Saurabh Nanda', title: 'Suman Saurabh Nanda',
  sections: [{ properties: { page }, children }] });
(async () => {
  fs.writeFileSync(path.join(out, 'Resume-Suman Nanda.docx'), await Packer.toBuffer(mk(resume)));
  fs.writeFileSync(path.join(out, 'Cover Letter-Suman Nanda.docx'), await Packer.toBuffer(mk(cover)));
  console.log('ok', out);
})();
