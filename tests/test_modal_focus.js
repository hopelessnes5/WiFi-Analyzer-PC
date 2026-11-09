const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'web', 'app.js'), 'utf8');

class FakeElement {
  constructor(document, id = '', { action = '', mac = '' } = {}) {
    this.document = document;
    this.id = id;
    this.dataset = { action, mac };
    this.parentElement = null;
    this.children = [];
    this.isConnected = true;
    this.classList = {
      values: new Set(),
      add: name => this.classList.values.add(name),
      remove: name => this.classList.values.delete(name),
      contains: name => this.classList.values.has(name),
    };
  }

  append(child) {
    child.parentElement = this;
    this.children.push(child);
    return child;
  }

  contains(element) {
    for (let current = element; current; current = current.parentElement) {
      if (current === this) return true;
    }
    return false;
  }

  closest(selector) {
    if (selector !== '.hidden') return null;
    for (let current = this; current; current = current.parentElement) {
      if (current.classList.contains('hidden')) return current;
    }
    return null;
  }

  getClientRects() {
    return this.closest('.hidden') ? [] : [this];
  }

  focus() {
    if (this.isConnected && this.getClientRects().length) this.document.activeElement = this;
  }

  querySelectorAll(selector) {
    if (selector.startsWith('a[href]')) return this.children.filter(child => child.focusable);
    return [];
  }
}

class FakeFocusable extends FakeElement {
  constructor(document, id) {
    super(document, id);
    this.focusable = true;
  }
}

class FakeDocument {
  constructor() {
    this.body = new FakeElement(this, 'body');
    this.activeElement = this.body;
    this.elements = new Map();
    this.dialogs = [];
    this.modelTriggers = [];
  }

  addDialog(id, focusableIds) {
    const dialog = new FakeElement(this, id);
    dialog.classList.add('hidden');
    for (const childId of focusableIds) dialog.append(new FakeFocusable(this, childId));
    this.dialogs.push(dialog);
    this.elements.set(id, dialog);
    for (const child of dialog.children) this.elements.set(child.id, child);
    return dialog;
  }

  addTrigger(mac) {
    const trigger = new FakeFocusable(this, `trigger-${mac}`);
    trigger.dataset = { action: 'model-modal-open', mac };
    this.modelTriggers.push(trigger);
    this.elements.set(trigger.id, trigger);
    return trigger;
  }

  getElementById(id) { return this.elements.get(id) || null; }

  querySelectorAll(selector) {
    if (selector === '.modal-backdrop:not(.hidden)') {
      return this.dialogs.filter(dialog => !dialog.classList.contains('hidden'));
    }
    if (selector === '[data-action="model-modal-open"]') return this.modelTriggers.filter(el => el.isConnected);
    return [];
  }
}

function makeContext() {
  const document = new FakeDocument();
  const alias = document.addDialog('alias-modal', ['alias-first', 'alias-last']);
  const model = document.addDialog('model-modal', ['model-first', 'model-last']);
  const returnFocusStart = source.indexOf('const ModalFocus = (() => {');
  const returnFocusEnd = source.indexOf('\nfunction downloadCsv', returnFocusStart);
  const updateStart = source.indexOf('async function updateModelLink(model){');
  const updateEnd = source.indexOf('\nfunction fillSettingsForm()', updateStart);
  assert.notEqual(updateStart, -1, 'updateModelLink exists in app.js');
  assert.notEqual(updateEnd, -1, 'updateModelLink boundary exists in app.js');

  const context = {
    document,
    state: { modelDialogMac: 'AA:BB:CC:DD:EE:FF', deviceData: { devices: [] }, routerSession: { connected: false } },
    $: id => document.getElementById(id),
    toast() {},
    async api() { return {}; },
    async loadMiHomeStatus() {},
    async deviceRefresh() {},
    async routerLoad() {},
    console,
  };
  vm.createContext(context);
  vm.runInContext(`${source.slice(returnFocusStart, returnFocusEnd)}\n${source.slice(updateStart, updateEnd)}\nglobalThis.testModalFocus = ModalFocus;`, context);
  return { context, document, alias, model };
}

test('modal opening focuses inside and Tab wraps at both ends', () => {
  const { context, document, alias } = makeContext();
  const opener = new FakeFocusable(document, 'opener');
  document.elements.set(opener.id, opener);
  opener.focus();
  context.testModalFocus.open('alias-modal', document.getElementById('alias-first'));
  assert.equal(document.activeElement.id, 'alias-first');

  let prevented = false;
  context.testModalFocus.handleKeydown({ key: 'Tab', shiftKey: true, preventDefault() { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(document.activeElement.id, 'alias-last');

  prevented = false;
  context.testModalFocus.handleKeydown({ key: 'Tab', shiftKey: false, preventDefault() { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(document.activeElement.id, 'alias-first');
  assert.equal(alias.classList.contains('hidden'), false);
});

test('Escape closes only the top dialog and restores focus through nested dialogs', () => {
  const { context, document } = makeContext();
  const opener = new FakeFocusable(document, 'page-opener');
  document.elements.set(opener.id, opener);
  opener.focus();
  context.testModalFocus.open('alias-modal', document.getElementById('alias-first'));
  context.testModalFocus.open('model-modal', document.getElementById('model-first'));

  const escape = () => context.testModalFocus.handleKeydown({ key: 'Escape', preventDefault() {}, stopPropagation() {} });
  escape();
  assert.equal(document.getElementById('model-modal').classList.contains('hidden'), true);
  assert.equal(document.getElementById('alias-modal').classList.contains('hidden'), false);
  assert.equal(document.activeElement.id, 'alias-first');

  escape();
  assert.equal(document.getElementById('alias-modal').classList.contains('hidden'), true);
  assert.equal(document.activeElement.id, 'page-opener');
});

test('closing a dialog does not steal focus after the user moved it outside', () => {
  const { context, document } = makeContext();
  const opener = new FakeFocusable(document, 'page-opener');
  const outside = new FakeFocusable(document, 'outside');
  document.elements.set(opener.id, opener);
  document.elements.set(outside.id, outside);
  opener.focus();
  context.testModalFocus.open('alias-modal', document.getElementById('alias-first'));
  outside.focus();
  context.testModalFocus.close('alias-modal');
  assert.equal(document.activeElement.id, 'outside');
});

test('model link refresh focuses the recreated trigger if the old one was removed', async () => {
  const { context, document } = makeContext();
  const oldTrigger = document.addTrigger(context.state.modelDialogMac);
  oldTrigger.focus();
  context.testModalFocus.open('model-modal', document.getElementById('model-first'));
  context.deviceRefresh = async () => {
    oldTrigger.isConnected = false;
    document.activeElement = document.body;
    document.addTrigger('AA:BB:CC:DD:EE:FF');
  };

  await context.updateModelLink('camera.v1');
  assert.equal(document.activeElement.id, 'trigger-AA:BB:CC:DD:EE:FF');
});

test('model link refresh leaves manually moved focus alone', async () => {
  const { context, document } = makeContext();
  const oldTrigger = document.addTrigger(context.state.modelDialogMac);
  const outside = new FakeFocusable(document, 'outside');
  document.elements.set(outside.id, outside);
  oldTrigger.focus();
  context.testModalFocus.open('model-modal', document.getElementById('model-first'));
  context.deviceRefresh = async () => {
    outside.focus();
    oldTrigger.isConnected = false;
    document.addTrigger('AA:BB:CC:DD:EE:FF');
  };

  await context.updateModelLink('camera.v1');
  assert.equal(document.activeElement.id, 'outside');
});
