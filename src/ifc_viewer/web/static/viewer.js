import * as THREE from 'https://esm.sh/three@0.160.0';
import { OrbitControls } from 'https://esm.sh/three@0.160.0/examples/jsm/controls/OrbitControls.js';

const store = document.getElementById('viewer-data-store');
const els = {
    container: document.getElementById('viewer-container'),
    status: document.getElementById('status-text'),
    fileInput: document.getElementById('file-input'),
    uploadBtn: document.getElementById('upload-btn'),
    loadDefaultBtn: document.getElementById('load-default-btn'),
    fitBtn: document.getElementById('fit-btn'),
    resetBtn: document.getElementById('reset-btn'),
    projectName: document.getElementById('project-name'),
    elementCount: document.getElementById('element-count'),
    typeCount: document.getElementById('type-count'),
    selectedId: document.getElementById('selected-id'),
    treeSearch: document.getElementById('tree-search'),
    tree: document.getElementById('tree'),
    selectionSummary: document.getElementById('selection-summary'),
    props: document.getElementById('props'),
};

const state = {
    modelGroup: null,
    selectedMesh: null,
    elements: [],
    meshesById: new Map(),
};

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0d1117);

const camera = new THREE.PerspectiveCamera(60, 1, 0.1, 5000);
camera.position.set(16, 12, 16);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
els.container.appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.target.set(0, 1.5, 0);

const ambient = new THREE.AmbientLight(0xffffff, 1.15);
scene.add(ambient);
const directional = new THREE.DirectionalLight(0xffffff, 1.2);
directional.position.set(10, 16, 8);
scene.add(directional);
scene.add(new THREE.GridHelper(80, 80, 0x35506b, 0x1f2d3d));
scene.add(new THREE.AxesHelper(4));

const raycaster = new THREE.Raycaster();
const mouse = new THREE.Vector2();

function setStatus(text) {
    els.status.textContent = text;
}

function resize() {
    const { clientWidth, clientHeight } = els.container;
    if (!clientWidth || !clientHeight) return;
    camera.aspect = clientWidth / clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(clientWidth, clientHeight, false);
}

new ResizeObserver(resize).observe(els.container);
resize();

function animate() {
    controls.update();
    renderer.render(scene, camera);
    requestAnimationFrame(animate);
}
animate();

function clearSelection() {
    if (state.selectedMesh?.material?.emissive) {
        state.selectedMesh.material.emissive.setHex(0x000000);
    }
    state.selectedMesh = null;
    els.selectedId.textContent = '—';
    els.selectionSummary.textContent = 'No element selected.';
    els.selectionSummary.className = 'selection-card muted';
    els.props.innerHTML = '<div class="muted">Pick an element to view properties.</div>';
}

function clearModel() {
    clearSelection();
    if (state.modelGroup) {
        state.modelGroup.traverse((child) => {
            if (child.geometry) child.geometry.dispose();
            if (child.material) child.material.dispose();
        });
        scene.remove(state.modelGroup);
    }
    state.modelGroup = null;
    state.elements = [];
    state.meshesById.clear();
    els.projectName.textContent = '—';
    els.elementCount.textContent = '0';
    els.typeCount.textContent = '0';
    els.tree.innerHTML = '<div class="muted">Load a model to inspect hierarchy.</div>';
}

function fitModel() {
    if (!state.modelGroup) return;
    const box = new THREE.Box3().setFromObject(state.modelGroup);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z) || 10;
    const distance = maxDim * 1.6;
    camera.position.copy(center.clone().add(new THREE.Vector3(distance, distance * 0.7, distance)));
    controls.target.copy(center);
    controls.update();
}

function resetCamera() {
    camera.position.set(16, 12, 16);
    controls.target.set(0, 1.5, 0);
    controls.update();
}

function updateProps(element) {
    const props = element.props || {};
    const baseProps = {
        Name: element.name,
        Type: element.type,
        GlobalId: element.globalId || '—',
    };
    els.props.innerHTML = '';

    for (const [label, value] of Object.entries({ ...baseProps, ...props })) {
        const row = document.createElement('div');
        row.className = 'prop-item';
        row.innerHTML = `<strong>${label}</strong><br><small>${value || '—'}</small>`;
        els.props.appendChild(row);
    }
}

function selectElement(element) {
    clearSelection();
    const mesh = state.meshesById.get(element.id);
    if (mesh?.material?.emissive) {
        mesh.material.emissive.setHex(0x2d8f9a);
    }
    state.selectedMesh = mesh || null;
    els.selectedId.textContent = String(element.id);
    els.selectionSummary.innerHTML = `<strong>${element.name || 'Selected element'}</strong><br><small>${element.type} · #${element.id}</small>`;
    els.selectionSummary.className = 'selection-card';
    updateProps(element);
}

function renderTree(items) {
    const query = (els.treeSearch.value || '').trim().toLowerCase();
    const filtered = !query
        ? items
        : items.filter((item) => `${item.name} ${item.type}`.toLowerCase().includes(query));

    els.tree.innerHTML = '';
    if (!filtered.length) {
        els.tree.innerHTML = '<div class="muted">No matching items.</div>';
        return;
    }

    filtered.slice(0, 250).forEach((item) => {
        const row = document.createElement('div');
        row.className = 'tree-item';
        const button = document.createElement('button');
        button.innerHTML = `<strong>${item.name || `Item ${item.id}`}</strong><br><small>${item.type} · #${item.id}</small>`;
        button.addEventListener('click', () => selectElement(item));
        row.appendChild(button);
        els.tree.appendChild(row);
    });
}

function buildMesh(element) {
    const geometryData = element.geometry;
    if (!geometryData?.verts?.length || !geometryData?.faces?.length) return null;

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(geometryData.verts, 3));
    geometry.setIndex(geometryData.faces);

    if (geometryData.normals?.length) {
        geometry.setAttribute('normal', new THREE.Float32BufferAttribute(geometryData.normals, 3));
    } else {
        geometry.computeVertexNormals();
    }

    const [r = 0.7, g = 0.7, b = 0.7] = element.colourRGB || [];
    const material = new THREE.MeshStandardMaterial({
        color: new THREE.Color(r, g, b),
        roughness: 0.82,
        metalness: 0.06,
    });

    const mesh = new THREE.Mesh(geometry, material);
    mesh.userData.element = element;
    return mesh;
}

function renderModel(payload, label = 'IFC model') {
    clearModel();

    const group = new THREE.Group();
    const elements = payload.elements || [];
    const visibleElements = elements.filter((element) => element.hasGeometry && element.geometry);

    visibleElements.forEach((element) => {
        const mesh = buildMesh(element);
        if (!mesh) return;
        state.meshesById.set(element.id, mesh);
        group.add(mesh);
    });

    state.modelGroup = group;
    state.elements = elements;
    scene.add(group);

    const projectName = payload.structure?.project?.name || 'Unnamed project';
    const typeCount = new Set(elements.map((element) => element.type)).size;

    els.projectName.textContent = projectName;
    els.elementCount.textContent = String(payload.stats?.totalElements ?? elements.length);
    els.typeCount.textContent = String(typeCount);
    renderTree(elements);
    fitModel();
    setStatus(`Loaded ${label}`);
}

async function fetchJson(url, options = {}) {
    const response = await fetch(url, options);
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.error || `HTTP ${response.status}`);
    }
    return data;
}

async function loadDefaultModel() {
    const endpoint = store?.dataset?.defaultEndpoint || '/api/default-model';
    setStatus('Loading default model...');
    const payload = await fetchJson(endpoint);
    renderModel(payload, 'Building-Architecture.ifc');
}

async function uploadCurrentFile() {
    const file = els.fileInput.files?.[0];
    if (!file) {
        setStatus('Choose an IFC file first.');
        return;
    }

    const endpoint = store?.dataset?.uploadEndpoint || '/api/upload';
    const formData = new FormData();
    formData.append('file', file);

    setStatus(`Uploading ${file.name}...`);
    const payload = await fetchJson(endpoint, { method: 'POST', body: formData });
    renderModel(payload, file.name);
}

function pick(event) {
    if (!state.modelGroup) return;
    const rect = renderer.domElement.getBoundingClientRect();
    mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
    mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(mouse, camera);
    const intersections = raycaster.intersectObjects(state.modelGroup.children, true);
    if (!intersections.length) return;
    const element = intersections[0].object.userData.element;
    if (element) selectElement(element);
}

renderer.domElement.addEventListener('dblclick', pick);
els.treeSearch.addEventListener('input', () => renderTree(state.elements));
els.loadDefaultBtn.addEventListener('click', () => loadDefaultModel().catch((err) => setStatus(err.message)));
els.uploadBtn.addEventListener('click', () => uploadCurrentFile().catch((err) => setStatus(err.message)));
els.fileInput.addEventListener('change', () => uploadCurrentFile().catch((err) => setStatus(err.message)));
els.fitBtn.addEventListener('click', fitModel);
els.resetBtn.addEventListener('click', resetCamera);

loadDefaultModel().catch((err) => setStatus(`Failed to load default model: ${err.message}`));
