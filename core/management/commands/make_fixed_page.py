"""make_fixed_page.py

A management command to generate HTML files that can be {% include'd %} by a
generic flatpage-like system. Input may be restructured text (.rst) or Markdown
(.md); the file's extension selects the converter.

I chose "fixed" page since I didn't want to confuse this with Django's flatpage
system.

This command reads input files from the directory PROJECT_PATH/fixed and writes
the HTML output to PROJECT_PATH/templates/fixed.

"""
import os.path
import glob

import docutils.core
import markdown
from django.core.management.base import LabelCommand, CommandError
from django.conf import settings


class Command(LabelCommand):
    help = "Generate HTML from restructured text or Markdown files"
    args = "<inputfile1> <inputfile2> ... | all"

    # file extension -> name of the method that converts it to HTML
    converters = {
        '.rst': 'transform_rst',
        '.md': 'transform_markdown',
    }

    def handle_label(self, filename, **kwargs):
        """Process input file(s)"""

        if not hasattr(settings, 'PROJECT_PATH'):
            raise CommandError("Please add a PROJECT_PATH setting")

        self.src_dir = os.path.join(settings.PROJECT_PATH, 'fixed')
        self.dst_dir = os.path.join(settings.PROJECT_PATH, 'templates', 'fixed')

        if filename == 'all':
            files = []
            for ext in self.converters:
                files.extend(os.path.basename(f) for f in
                        glob.glob("%s%s*%s" % (self.src_dir, os.path.sep, ext)))

            # Two sources for one page would silently overwrite each other.
            pages = [os.path.splitext(f)[0] for f in files]
            dupes = sorted({p for p in pages if pages.count(p) > 1})
            if dupes:
                raise CommandError("More than one source file for: %s" %
                        ", ".join(dupes))
        else:
            files = [filename]

        for f in files:
            self.process_page(f)

    def process_page(self, filename):
        """Processes one fixed page"""

        ext = os.path.splitext(filename)[1]
        if ext not in self.converters:
            raise CommandError("%s: unsupported file type; expected one of %s"
                    % (filename, ", ".join(self.converters)))

        # retrieve source text
        src_path = os.path.join(self.src_dir, filename)
        try:
            with open(src_path, 'r', encoding='utf-8') as f:
                src_text = f.read()
        except IOError as ex:
            raise CommandError(str(ex))

        # transform text
        content = getattr(self, self.converters[ext])(src_text)

        # write output
        basename = os.path.splitext(os.path.basename(filename))[0]
        dst_path = os.path.join(self.dst_dir, '%s.html' % basename)

        try:
            with open(dst_path, 'w', encoding='utf-8') as f:
                f.write(content)
        except IOError as ex:
            raise CommandError(str(ex))

        prefix = os.path.commonprefix([src_path, dst_path])
        self.stdout.write("%s -> %s\n" % (filename, dst_path[len(prefix):]))

    def transform_rst(self, src_text):
        """Transforms input restructured text to HTML"""

        # `writer=`, not `writer_name=`: the latter is deprecated and goes away
        # in Docutils 2.0. Both take the same name string and produce
        # byte-identical output.
        return docutils.core.publish_parts(src_text, writer='html',
                settings_overrides={
                    'doctitle_xform': False,
                    'initial_header_level': 2,
                    })['html_body']

    def transform_markdown(self, src_text):
        """Transforms input Markdown to HTML"""

        # Not core.markup: that is for member content, and its nl2br extension
        # would break every hard-wrapped line. These files are our own.
        # `toc` gives every heading an id and replaces a [TOC] line with a list
        # of links to them, so a page can link to one of its own sections. The
        # list starts at ###: the ## heading is the page's title.
        return markdown.markdown(src_text, extensions=['toc'],
                extension_configs={'toc': {'toc_depth': '3-6'}})
