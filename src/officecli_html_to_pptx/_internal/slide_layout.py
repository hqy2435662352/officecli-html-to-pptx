"""Slide activation shared by the editor, export measurements and comparison images."""

SHOW_SLIDE_JS = """index => {
    const original = Symbol.for('officecli.originalSlideDisplay');
    document.querySelectorAll('.slide').forEach((slide, i) => {
        // Later capture passes revisit the same slides after their inline display was changed.
        slide[original] ??= [slide.style.display, slide.style.getPropertyPriority('display')];
        slide.classList.toggle('active', i === index);
        if (i === index) {
            slide.style.setProperty('display', ...slide[original]);
            if (getComputedStyle(slide).display === 'none') slide.style.setProperty('display', 'flex', 'important');
        } else {
            slide.style.setProperty('display', 'none', 'important');
        }
    });
}"""
