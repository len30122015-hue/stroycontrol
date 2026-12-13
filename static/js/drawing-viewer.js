(function () {
    const viewer = document.getElementById('drawing-viewer');
    if (!viewer) return;
    const wrap = document.getElementById('drawing-canvas-wrap');
    const marksBox = document.getElementById('drawing-marks');
    const popup = document.getElementById('mark-popup');
    const dialog = document.getElementById('mark-dialog');
    const markButton = document.getElementById('mark-mode');
    const colors = { DEFECT: '#ef4444', WORK: '#3b82f6', INSPECTION: '#22c55e' };
    let pdfDoc = null;
    let pdfPage = 1;
    let pdfScale = 1.1;

    function placeMarks(marks) {
        marksBox.innerHTML = '';
        marks.forEach(function (mark) {
            const dot = document.createElement('button');
            dot.type = 'button';
            dot.className = 'drawing-dot';
            dot.style.left = mark.x_position + '%';
            dot.style.top = mark.y_position + '%';
            dot.style.background = colors[mark.mark_type] || '#0f6e78';
            dot.addEventListener('click', function (event) {
                event.stopPropagation();
                popup.classList.remove('hidden');
                popup.innerHTML =
                    '<strong>' + (mark.mark_type_display || mark.mark_type) + '</strong>' +
                    '<p>' + (mark.comment || 'Без комментария') + '</p>' +
                    (mark.task_title ? '<p>Задача: ' + mark.task_title + '</p>' : '') +
                    '<p class="opacity-60">' + (mark.created_at || '').slice(0, 10) + '</p>';
                popup.style.left = mark.x_position + '%';
                popup.style.top = mark.y_position + '%';
            });
            marksBox.appendChild(dot);
        });
    }

    function loadMarks(url) {
        return fetch(url, { headers: { 'Accept': 'application/json' }, credentials: 'same-origin' })
            .then(function (response) { return response.json(); })
            .then(function (data) {
                placeMarks(data.marks || []);
                return data;
            });
    }

    function showImage(url) {
        wrap.innerHTML = '';
        const img = document.createElement('img');
        img.id = 'drawing-image';
        img.src = url;
        img.alt = '';
        img.className = 'w-full transition duration-300 hover:scale-150 origin-top-left';
        wrap.appendChild(img);
        wrap.appendChild(marksBox);
    }

    function renderPdf() {
        if (!pdfDoc || !window.pdfjsLib) return;
        pdfDoc.getPage(pdfPage).then(function (page) {
            const viewport = page.getViewport({ scale: pdfScale });
            let canvas = document.getElementById('pdf-canvas');
            if (!canvas) {
                wrap.innerHTML = '';
                canvas = document.createElement('canvas');
                canvas.id = 'pdf-canvas';
                wrap.appendChild(canvas);
                wrap.appendChild(marksBox);
            }
            canvas.width = viewport.width;
            canvas.height = viewport.height;
            page.render({ canvasContext: canvas.getContext('2d'), viewport: viewport });
            const label = document.getElementById('pdf-page');
            if (label) label.textContent = pdfPage + ' / ' + pdfDoc.numPages;
        });
    }

    function openPdf(url) {
        if (!window.pdfjsLib) return;
        pdfjsLib.GlobalWorkerOptions.workerSrc = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
        pdfjsLib.getDocument(url).promise.then(function (doc) {
            pdfDoc = doc;
            pdfPage = 1;
            renderPdf();
        });
    }

    loadMarks(viewer.dataset.marksUrl);
    if (viewer.dataset.isPdf === '1') openPdf(viewer.dataset.fileUrl);

    document.querySelectorAll('.version-btn').forEach(function (button) {
        button.addEventListener('click', function () {
            document.querySelectorAll('.version-btn').forEach(function (item) {
                item.classList.remove('btn-primary');
                item.classList.add('btn-ghost');
            });
            button.classList.add('btn-primary');
            button.classList.remove('btn-ghost');
            loadMarks(button.dataset.url).then(function (data) {
                if (data.is_pdf) openPdf(data.file_url);
                else showImage(data.file_url);
            });
        });
    });

    const prev = document.getElementById('pdf-prev');
    const next = document.getElementById('pdf-next');
    if (prev) prev.addEventListener('click', function () { if (pdfPage > 1) { pdfPage -= 1; renderPdf(); } });
    if (next) next.addEventListener('click', function () { if (pdfDoc && pdfPage < pdfDoc.numPages) { pdfPage += 1; renderPdf(); } });
    const zoomOut = document.getElementById('pdf-out');
    const zoomIn = document.getElementById('pdf-in');
    if (zoomOut) zoomOut.addEventListener('click', function () { pdfScale = Math.max(0.5, pdfScale - 0.2); renderPdf(); });
    if (zoomIn) zoomIn.addEventListener('click', function () { pdfScale = Math.min(3, pdfScale + 0.2); renderPdf(); });

    if (markButton && dialog) {
        markButton.addEventListener('click', function () {
            viewer.classList.toggle('drawing-mark-mode');
        });
        wrap.addEventListener('click', function (event) {
            if (!viewer.classList.contains('drawing-mark-mode')) return;
            if (event.target.closest('.drawing-dot')) return;
            const width = wrap.offsetWidth || 1;
            const height = wrap.offsetHeight || 1;
            const rect = wrap.getBoundingClientRect();
            const x = ((event.clientX - rect.left) / width) * 100;
            const y = ((event.clientY - rect.top) / height) * 100;
            document.getElementById('id_mark-x_position').value = Math.max(0, Math.min(100, x)).toFixed(2);
            document.getElementById('id_mark-y_position').value = Math.max(0, Math.min(100, y)).toFixed(2);
            dialog.showModal();
        });
        document.getElementById('mark-cancel').addEventListener('click', function () { dialog.close(); });
        const taskToggle = document.querySelector('#mark-form input[name="mark-create_task"]');
        const taskFields = document.getElementById('task-fields');
        if (taskToggle) {
            taskToggle.addEventListener('change', function () {
                taskFields.classList.toggle('hidden', !taskToggle.checked);
            });
        }
    }

    document.querySelectorAll('.star-row').forEach(function (row) {
        const input = document.getElementById(row.dataset.target);
        for (let index = 1; index <= 5; index += 1) {
            const star = document.createElement('button');
            star.type = 'button';
            star.className = 'star-btn';
            star.dataset.index = String(index);
            star.innerHTML = '<svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true"><path d="M12 3.2 14.4 8.8 20.5 9.4 15.8 13.5 17.2 19.5 12 16.4 6.8 19.5 8.2 13.5 3.5 9.4 9.6 8.8Z"></path></svg>';
            star.addEventListener('click', function () {
                input.value = index;
                row.querySelectorAll('.star-btn').forEach(function (item) {
                    item.classList.toggle('filled', Number(item.dataset.index) <= index);
                });
            });
            row.appendChild(star);
        }
    });
})();
