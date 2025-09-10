<template>
  <div class="container max-w-[96rem] h-screen">
    <div class="p-6">
      <div class="w-full">
        <ClientOnly>
          <LibraryTipTapEditor v-model="content" />
        </ClientOnly>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
const content = `<h1>Playground</h1><p>Table of Contents</p><p>The Table of Contents (TOC) feature allows you to create an automatically updated overview of your document's structure.</p><p>The features highlighted in this document truly make your note-taking experience more enjoyable and organized!.</p><p>How to use the Table of Contents:</p><ul><li><p>Type "/toc" and press Enter to create the TOC.</p></li></ul><ul><li><p>The TOC updates automatically when you modify headings in the document.</p></li></ul><h2>Example Content represents a concept that is both versatile and adaptable, applicable across a multitude of contexts.</h2><p>This is an example of content that would be reflected in the Table of Contents.</p><h3>Subsection</h3><p>Adding or modifying headings in your document will automatically update the TOC.</p><h2>Benefits of Using TOC</h2><p>A Table of Contents improves document navigation and provides a quick overview of your content structure.</p><h2>AI Menu</h2><p>Generate and refine content with AI.</p><p>Access the AI menu in many ways:</p><ol><li><p>Press "⌘ + J".</p></li></ol><ol start="2"><li><p>Select text and click "Ask AI" in the floating toolbar</p></li></ol><ol start="3"><li><p>Click ⋮⋮ or right-click a block and select "Ask AI"</p></li></ol><ol start="4"><li><p>Type "/ai"</p></li></ol><ol start="5"><li><p>Press space in an empty block. Try it out:</p></li></ol><ul><li><p><br class="ProseMirror-trailingBreak"></p></li></ul><p>Once opened, you can:</p><ul><li><p>Type a prompt or use preset commands</p></li></ul><ul><li><p>Use arrow keys to navigate, Enter to select</p></li></ul><p>Generating commands:</p><ul><li><p>Continue writing</p></li></ul><ul><li><p>Add a summary</p></li></ul><ul><li><p>Explain</p></li></ul><p>Generating suggestions:</p><ul><li><p>Accept</p></li></ul><ul><li><p>Discard</p></li></ul><ul><li><p>Try again</p></li></ul><p>Editing commands:</p><ul><li><p>Improve writing</p></li></ul><ul><li><p>Make it longer or shorter</p></li></ul><ul><li><p>Fix spelling &amp; grammar</p></li></ul><ul><li><p>Simplify language</p></li></ul><ul><li><p>Translate</p></li></ul><p>Editing suggestions:</p><ul><li><p>Replace the selection</p></li></ul><ul><li><p>Insert below</p></li></ul><ul><li><p>Discard</p></li></ul><ul><li><p>Try again</p></li></ul><p>💡 The AI chat keeps a history of the conversation until you accept or discard the changes. Clicking outside or pressing Escape resets the chat.</p>`
</script>
