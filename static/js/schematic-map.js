/**
 * Схематическая голограмма города: слой Брянска и слой объекта.
 */
(function () {
    'use strict';

    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text == null ? '' : String(text);
        return div.innerHTML;
    }

    function markerColor(project) {
        const status = project.status;
        if (status === 'ON_HOLD' || status === 'CANCELLED') return '#ef4444';
        if (status === 'IN_PROGRESS') {
            if (project.has_delayed_stages || (project.lag || 0) > 20) return '#eab308';
            return '#0f9f6e';
        }
        if (status === 'COMPLETED') return '#0f9f6e';
        return '#0f6e78';
    }

    function projectPoint(project, centerLat, centerLng, spanLat, spanLng) {
        let x = 50 + ((project.longitude - centerLng) / spanLng) * 100;
        let y = 50 - ((project.latitude - centerLat) / spanLat) * 100;
        x = Math.max(6, Math.min(94, x));
        y = Math.max(8, Math.min(92, y));
        return { x: x, y: y };
    }

    function districtKey(project, centerLat, centerLng) {
        const north = project.latitude >= centerLat;
        const east = project.longitude >= centerLng;
        if (north && east) return 'sovetsky';
        if (north && !east) return 'bezhitsky';
        if (!north && !east) return 'fokinsky';
        return 'volodarsky';
    }

    function districtFrame(key, centerLat, centerLng) {
        const shiftLat = 0.022;
        const shiftLng = 0.03;
        const frames = {
            bezhitsky: { name: 'Бежицкий', lat: centerLat + shiftLat, lng: centerLng - shiftLng },
            sovetsky: { name: 'Советский', lat: centerLat + shiftLat, lng: centerLng + shiftLng },
            fokinsky: { name: 'Фокинский', lat: centerLat - shiftLat, lng: centerLng - shiftLng },
            volodarsky: { name: 'Володарский', lat: centerLat - shiftLat, lng: centerLng + shiftLng },
        };
        return frames[key];
    }

    function renderNodes(box, projects, onSelect, centerLat, centerLng, spanLat, spanLng) {
        box.innerHTML = '';
        projects.forEach(function (project) {
            if (project.latitude == null || project.longitude == null) return;
            const point = projectPoint(project, centerLat, centerLng, spanLat, spanLng);
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'holo-node';
            button.style.left = point.x + '%';
            button.style.top = point.y + '%';
            button.style.setProperty('--node', markerColor(project));
            button.title = project.name;
            button.innerHTML = '<span class="holo-node-label">' + escapeHtml(project.name) + '</span>';
            button.addEventListener('click', function () { onSelect(project); });
            box.appendChild(button);
        });
    }

    function showLayer(root, name) {
        root.querySelectorAll('.holo-layer').forEach(function (layer) {
            layer.classList.toggle('is-on', layer.dataset.layer === name);
        });
        const onObject = name === 'object';
        root.classList.toggle('is-object', onObject);
        const page = root.closest('.map-page');
        if (page) page.classList.toggle('is-object', onObject);
    }

    function stageTone(stage) {
        if (stage.status === 'COMPLETED') return 'done';
        if (stage.is_overdue || stage.status === 'DELAYED') return 'late';
        if (stage.status === 'IN_PROGRESS') return 'work';
        return 'wait';
    }

    function taskTone(task) {
        if (task.status === 'RESOLVED' || task.status === 'CLOSED') return 'done';
        if (task.is_overdue) return 'late';
        if (task.status === 'IN_PROGRESS') return 'work';
        return 'wait';
    }

    function mountFlow(host, stages, tasks) {
        if (!stages || !stages.length) {
            host.innerHTML = '<p class="flow-empty">Этапы ещё не нанесены на схему.</p>';
            return;
        }
        const ordered = stages.slice().sort(function (a, b) {
            return (a.order || 0) - (b.order || 0) || a.id - b.id;
        });
        const byStage = {};
        (tasks || []).forEach(function (task) {
            const key = task.stage_id || 0;
            if (!byStage[key]) byStage[key] = [];
            byStage[key].push(task);
        });

        const stageW = 188;
        const stageH = 112;
        const gapX = 64;
        const taskW = 176;
        const taskStep = 82;
        const nodes = [];
        const edges = [];
        ordered.forEach(function (stage, index) {
            const x = 32 + index * (stageW + gapX);
            const y = 36;
            const id = 's' + stage.id;
            nodes.push({ id: id, kind: 'stage', x: x, y: y, w: stageW, stage: stage, step: index + 1 });
            if (index > 0) edges.push({ from: 's' + ordered[index - 1].id, to: id });
            let previous = id;
            (byStage[stage.id] || []).forEach(function (task, taskIndex) {
                const taskId = 't' + task.id;
                nodes.push({
                    id: taskId,
                    kind: 'task',
                    x: x + 6,
                    y: y + stageH + 48 + taskIndex * taskStep,
                    w: taskW,
                    task: task,
                    parent: id,
                });
                edges.push({ from: previous, to: taskId });
                previous = taskId;
            });
        });
        (byStage[0] || []).forEach(function (task, taskIndex) {
            const taskId = 't' + task.id;
            nodes.push({
                id: taskId,
                kind: 'task',
                x: 32 + ordered.length * (stageW + gapX),
                y: 36 + taskIndex * taskStep,
                w: taskW,
                task: task,
            });
        });

        const marker = 'flow-arrow-' + Math.random().toString(36).slice(2, 8);
        host.innerHTML =
            '<div class="flow-board">' +
                '<div class="flow-toolbar">' +
                    '<span>Тяните фон — сдвинется схема, тяните блок — сдвинется шаг</span>' +
                    '<button type="button" class="flow-reset">Сбросить</button>' +
                '</div>' +
                '<div class="flow-viewport">' +
                    '<div class="flow-world">' +
                        '<svg class="flow-links" aria-hidden="true">' +
                            '<defs><marker id="' + marker + '" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">' +
                            '<path d="M0 0 L8 4 L0 8 Z" fill="#0f6e78"></path></marker></defs>' +
                        '</svg>' +
                        nodes.map(function (node) {
                            if (node.kind === 'stage') {
                                const stage = node.stage;
                                return '<article class="flow-node tone-' + stageTone(stage) + '" data-id="' + node.id + '" data-kind="stage">' +
                                    '<div class="flow-kicker">Этап ' + node.step + '</div>' +
                                    '<strong>' + escapeHtml(stage.name) + '</strong>' +
                                    '<div class="flow-status">' + escapeHtml(stage.status_display || '') + '</div>' +
                                    '<div class="flow-bar"><span style="width:' + (stage.actual_progress || 0) + '%"></span></div>' +
                                    '<div class="flow-pct">' + (stage.actual_progress || 0) + '%</div>' +
                                '</article>';
                            }
                            const task = node.task;
                            const due = task.due_date ? ', ' + task.due_date : '';
                            return '<article class="flow-node flow-task tone-' + taskTone(task) + '" data-id="' + node.id + '" data-kind="task"' +
                                (node.parent ? ' data-parent="' + node.parent + '"' : '') + '>' +
                                '<div class="flow-kicker">Задача</div>' +
                                '<strong>' + escapeHtml(task.title) + '</strong>' +
                                '<div class="flow-status">' + escapeHtml(task.status_display || '') + escapeHtml(due) + '</div>' +
                            '</article>';
                        }).join('') +
                    '</div>' +
                '</div>' +
            '</div>';

        const board = host.querySelector('.flow-board');
        const viewport = host.querySelector('.flow-viewport');
        const world = host.querySelector('.flow-world');
        const svg = host.querySelector('.flow-links');
        const home = {};
        nodes.forEach(function (node) {
            const el = world.querySelector('[data-id="' + node.id + '"]');
            el.style.left = node.x + 'px';
            el.style.top = node.y + 'px';
            el.style.width = node.w + 'px';
            home[node.id] = { x: node.x, y: node.y };
        });

        let panX = 0;
        let panY = 0;
        let drag = null;

        function applyPan() {
            world.style.transform = 'translate(' + panX + 'px,' + panY + 'px)';
        }

        function drawLinks() {
            const pos = {};
            let maxX = 200;
            let maxY = 160;
            world.querySelectorAll('.flow-node').forEach(function (el) {
                const x = parseFloat(el.style.left) || 0;
                const y = parseFloat(el.style.top) || 0;
                const w = el.offsetWidth;
                const h = el.offsetHeight;
                pos[el.dataset.id] = { x: x, y: y, w: w, h: h };
                maxX = Math.max(maxX, x + w + 48);
                maxY = Math.max(maxY, y + h + 48);
            });
            svg.setAttribute('width', maxX);
            svg.setAttribute('height', maxY);
            const markup = edges.map(function (edge) {
                const a = pos[edge.from];
                const b = pos[edge.to];
                if (!a || !b) return '';
                const horizontal = Math.abs((b.x + b.w / 2) - (a.x + a.w / 2)) >= Math.abs((b.y + b.h / 2) - (a.y + a.h / 2));
                let x1;
                let y1;
                let x2;
                let y2;
                if (horizontal) {
                    const forward = b.x >= a.x;
                    x1 = forward ? a.x + a.w : a.x;
                    y1 = a.y + a.h / 2;
                    x2 = forward ? b.x : b.x + b.w;
                    y2 = b.y + b.h / 2;
                } else {
                    const down = b.y >= a.y;
                    x1 = a.x + a.w / 2;
                    y1 = down ? a.y + a.h : a.y;
                    x2 = b.x + b.w / 2;
                    y2 = down ? b.y : b.y + b.h;
                }
                const c1 = horizontal ? ((x1 + x2) / 2) + ' ' + y1 : x1 + ' ' + ((y1 + y2) / 2);
                const c2 = horizontal ? ((x1 + x2) / 2) + ' ' + y2 : x2 + ' ' + ((y1 + y2) / 2);
                return '<path d="M ' + x1 + ' ' + y1 + ' C ' + c1 + ', ' + c2 + ', ' + x2 + ' ' + y2 + '" marker-end="url(#' + marker + ')"></path>';
            }).join('');
            const defs = svg.querySelector('defs');
            svg.innerHTML = defs.outerHTML + markup;
        }

        function groupOf(node) {
            const items = [{ el: node, x: parseFloat(node.style.left) || 0, y: parseFloat(node.style.top) || 0 }];
            if (node.dataset.kind === 'stage') {
                world.querySelectorAll('.flow-node[data-parent="' + node.dataset.id + '"]').forEach(function (el) {
                    items.push({ el: el, x: parseFloat(el.style.left) || 0, y: parseFloat(el.style.top) || 0 });
                });
            }
            return items;
        }

        viewport.addEventListener('pointerdown', function (event) {
            if (event.button !== 0) return;
            const node = event.target.closest('.flow-node');
            drag = node
                ? { type: 'node', items: groupOf(node), sx: event.clientX, sy: event.clientY }
                : { type: 'pan', sx: event.clientX, sy: event.clientY, px: panX, py: panY };
            board.classList.add('is-grabbing');
            viewport.setPointerCapture(event.pointerId);
        });
        viewport.addEventListener('pointermove', function (event) {
            if (!drag) return;
            const dx = event.clientX - drag.sx;
            const dy = event.clientY - drag.sy;
            if (drag.type === 'pan') {
                panX = drag.px + dx;
                panY = drag.py + dy;
                applyPan();
                return;
            }
            drag.items.forEach(function (item) {
                item.el.style.left = (item.x + dx) + 'px';
                item.el.style.top = (item.y + dy) + 'px';
            });
            drawLinks();
        });
        function endDrag() {
            drag = null;
            board.classList.remove('is-grabbing');
        }
        viewport.addEventListener('pointerup', endDrag);
        viewport.addEventListener('pointercancel', endDrag);
        host.querySelector('.flow-reset').addEventListener('click', function () {
            panX = 0;
            panY = 0;
            applyPan();
            world.querySelectorAll('.flow-node').forEach(function (el) {
                const origin = home[el.dataset.id];
                el.style.left = origin.x + 'px';
                el.style.top = origin.y + 'px';
            });
            drawLinks();
        });
        drawLinks();
    }

    function renderPrivateObject(root, data) {
        const body = root.querySelector('#holo-object-body');
        const report = data.can_create_report
            ? '<a class="btn btn-outline btn-sm" href="' + data.report_url + '">Создать отчёт</a>'
            : '';
        body.innerHTML =
            '<div class="site-layout">' +
                '<div class="site-plan">' +
                    '<div class="holo-kicker mb-2">Слой объекта блок-схема</div>' +
                    '<div class="flow-host"></div>' +
                '</div>' +
                '<aside class="site-hud">' +
                    '<div class="holo-kicker">Объект</div>' +
                    '<h2 class="text-xl font-bold mt-1">' + escapeHtml(data.name) + '</h2>' +
                    '<p class="text-sm mt-1">' + escapeHtml(data.address || '') + '</p>' +
                    '<p class="text-sm mt-2">' + escapeHtml(data.status_display || '') + ', ' + (data.progress || 0) + '%</p>' +
                    '<progress class="progress progress-accent w-full mt-1" value="' + (data.progress || 0) + '" max="100"></progress>' +
                    '<p class="text-sm mt-3">Подрядчик: ' + escapeHtml(data.contractor_name || '—') + '</p>' +
                    '<div class="flex flex-wrap gap-2 mt-4">' +
                        '<a class="btn btn-primary btn-sm" href="' + data.detail_url + '">Открыть проект</a>' +
                        report +
                    '</div>' +
                '</aside>' +
            '</div>';
        mountFlow(body.querySelector('.flow-host'), data.stages, data.tasks);
        showLayer(root, 'object');
    }

    function compareMarkup(project) {
        if (!project.before_url || !project.now_url) return '';
        return (
            '<div class="compare mt-4">' +
                '<img class="compare-before" src="' + escapeHtml(project.before_url) + '" alt="Площадка до начала работ">' +
                '<img class="compare-after" src="' + escapeHtml(project.now_url) + '" alt="Площадка сейчас">' +
                '<div class="compare-bar"></div>' +
                '<span class="compare-tag compare-tag-before">До</span>' +
                '<span class="compare-tag compare-tag-after">Сейчас</span>' +
                '<input type="range" min="0" max="100" value="56" aria-label="Сравнение: до и сейчас">' +
            '</div>'
        );
    }

    function mountCompare(root) {
        root.querySelectorAll('.compare').forEach(function (box) {
            const after = box.querySelector('.compare-after');
            const bar = box.querySelector('.compare-bar');
            const input = box.querySelector('input');
            function paint() {
                const value = Number(input.value);
                after.style.clipPath = 'inset(0 0 0 ' + value + '%)';
                bar.style.left = value + '%';
            }
            input.addEventListener('input', paint);
            paint();
        });
    }

    function renderPublicObject(root, project, subscribeUrl, csrf) {
        const body = root.querySelector('#holo-object-body');
        body.innerHTML =
            '<div class="site-layout">' +
                '<div class="site-plan">' +
                    '<div class="holo-kicker mb-2">Слой объекта</div>' +
                    '<div class="site-footprint">' +
                        '<div class="site-zone"><strong>' + escapeHtml(project.current_stage || 'Площадка') + '</strong>' +
                        '<div class="text-sm">Текущий контур работ</div></div>' +
                    '</div>' +
                '</div>' +
                '<aside class="site-hud">' +
                    '<h2 class="text-xl font-bold">' + escapeHtml(project.name) + '</h2>' +
                    '<p class="text-sm mt-1">' + escapeHtml(project.address || '') + '</p>' +
                    '<p class="text-sm mt-2">Сдача: ' + escapeHtml(project.planned_end_date || '—') + '</p>' +
                    compareMarkup(project) +
                    '<form class="public-subscribe space-y-2 mt-4">' +
                        '<input type="email" required placeholder="Email для уведомлений" class="input input-bordered input-sm w-full">' +
                        '<button type="submit" class="btn btn-primary btn-sm">Подписаться</button>' +
                        '<div class="subscribe-msg text-xs"></div>' +
                    '</form>' +
                '</aside>' +
            '</div>';
        const form = body.querySelector('.public-subscribe');
        form.addEventListener('submit', function (event) {
            event.preventDefault();
            const msg = form.querySelector('.subscribe-msg');
            fetch(subscribeUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrf,
                    'Accept': 'application/json',
                },
                body: JSON.stringify({
                    email: form.querySelector('input').value,
                    project_id: project.id,
                }),
            })
                .then(function (res) { return res.json(); })
                .then(function (data) { msg.textContent = data.message || data.error || 'Готово'; })
                .catch(function () { msg.textContent = 'Не удалось оформить подписку'; });
        });
        mountCompare(body);
        showLayer(root, 'object');
    }

    function mount(root) {
        const mode = root.dataset.mode || 'private';
        const listUrl = root.dataset.listUrl;
        const centerLat = parseFloat(root.dataset.centerLat);
        const centerLng = parseFloat(root.dataset.centerLng);
        let projects = [];
        let currentDistrict = '';

        function queryUrl() {
            if (mode !== 'private') return listUrl;
            const params = new URLSearchParams();
            const status = document.getElementById('filter-status');
            const contractor = document.getElementById('filter-contractor');
            const q = document.getElementById('filter-q');
            if (status && status.value) params.set('status', status.value);
            if (contractor && contractor.value) params.set('contractor', contractor.value);
            if (q && q.value.trim()) params.set('q', q.value.trim());
            const qs = params.toString();
            return qs ? listUrl + '?' + qs : listUrl;
        }

        function load() {
            fetch(queryUrl(), {
                headers: { 'Accept': 'application/json' },
                credentials: 'same-origin',
            })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    projects = data;
                    paint();
                })
                .catch(function (err) { console.error('Схема не загрузилась', err); });
        }

        function selectProject(project) {
            if (mode === 'public') {
                renderPublicObject(
                    root,
                    project,
                    root.dataset.subscribeUrl,
                    (document.querySelector('[name=csrfmiddlewaretoken]') || {}).value || ''
                );
                return;
            }
            const tpl = root.dataset.detailUrl || '';
            fetch(tpl.replace('/0/', '/' + project.id + '/'), {
                headers: { 'Accept': 'application/json' },
                credentials: 'same-origin',
            })
                .then(function (res) { return res.json(); })
                .then(function (data) { renderPrivateObject(root, data); });
        }

        function paint() {
            const cityBox = root.querySelector('#holo-nodes');
            renderNodes(cityBox, projects, selectProject, centerLat, centerLng, 0.09, 0.12);
            const cityEmpty = root.querySelector('#holo-empty');
            if (cityEmpty) cityEmpty.hidden = projects.length > 0;
            if (currentDistrict) openDistrict(currentDistrict, false);
        }

        function setSwitch(district) {
            root.querySelectorAll('#holo-switch button').forEach(function (button) {
                button.classList.toggle('is-active', (button.dataset.district || '') === district);
            });
        }

        function openDistrict(key, focus) {
            const frame = districtFrame(key, centerLat, centerLng);
            if (!frame) return;
            currentDistrict = key;
            const title = root.querySelector('#district-title');
            const plateLabel = root.querySelector('#district-plate-label');
            if (title) title.textContent = frame.name;
            if (plateLabel) plateLabel.textContent = frame.name.toUpperCase();
            const local = projects.filter(function (project) {
                return districtKey(project, centerLat, centerLng) === key;
            });
            renderNodes(
                root.querySelector('#district-nodes'),
                local,
                selectProject,
                frame.lat,
                frame.lng,
                0.045,
                0.06
            );
            const empty = root.querySelector('#district-empty');
            if (empty) empty.hidden = local.length > 0;
            setSwitch(key);
            const back = root.querySelector('#holo-back');
            if (back) back.textContent = '← К району';
            if (focus !== false) showLayer(root, 'district');
        }

        function openCity() {
            currentDistrict = '';
            setSwitch('');
            const back = root.querySelector('#holo-back');
            if (back) back.textContent = '← К схеме города';
            showLayer(root, 'city');
        }

        root.querySelectorAll('[data-district]').forEach(function (button) {
            button.addEventListener('click', function (event) {
                event.stopPropagation();
                const key = button.dataset.district || '';
                if (!key) openCity();
                else openDistrict(key);
            });
        });

        const back = root.querySelector('#holo-back');
        if (back) {
            back.addEventListener('click', function () {
                if (currentDistrict) showLayer(root, 'district');
                else openCity();
            });
        }
        const districtBack = root.querySelector('#holo-district-back');
        if (districtBack) districtBack.addEventListener('click', openCity);

        ['filter-status', 'filter-contractor'].forEach(function (id) {
            const el = document.getElementById(id);
            if (el) el.addEventListener('change', load);
        });
        const search = document.getElementById('filter-q');
        if (search) {
            let timer;
            search.addEventListener('input', function () {
                clearTimeout(timer);
                timer = setTimeout(load, 300);
            });
        }

        showLayer(root, 'city');
        load();
    }

    document.addEventListener('DOMContentLoaded', function () {
        document.querySelectorAll('[data-schematic-map]').forEach(mount);
    });
})();
