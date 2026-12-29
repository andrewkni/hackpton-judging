"use client";

import { useRef } from "react";

export default function AboutApp() {
  const dialog = useRef<HTMLDialogElement>(null);

  return <>
    <button type="button" aria-haspopup="dialog" className="about-link"
      onClick={() => {
        dialog.current?.showModal();
        dialog.current?.scrollTo(0, 0);
      }}>
      About this app
    </button>
    <dialog ref={dialog} aria-labelledby="about-title" className="about-app">
      <div className="sticky top-0 flex items-center justify-between border-b border-slate-200 bg-[#faf9f6] px-5 py-2 sm:px-8">
        <span className="text-xs font-semibold uppercase tracking-widest text-slate-600">About the app</span>
        <button type="button" aria-label="Close" className="grid size-11 place-items-center border-0! bg-transparent! p-0! hover:bg-slate-200!"
          onClick={() => dialog.current?.close()}>
          <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
            <path d="M5 5l10 10M15 5L5 15"/>
          </svg>
        </button>
      </div>
      <article className="space-y-4 px-5 py-6 sm:px-8 sm:py-8">
        <h2 id="about-title" className="text-2xl! leading-tight sm:text-3xl!">About the HackPrinceton Judging App</h2>
        <p>Hi! My name is Andrew, and I’m one of the organizers of HackPrinceton. My philosophy behind the app is to make it both minimal and robust.</p>
        <p>Previously, organizers had to figure out which teams each judge should visit and manually
          enter their scores into a Google Sheet. With hundreds of projects, this ends up being a lot of
          repetitive work. I built this app so judges can enter their own rankings and automatically
          get their next batch of five teams.</p>
        <p>One of my main goals was to make judging fairer while keeping the algorithm relatively simple.
          The app prioritizes teams that have been judged fewer times. It also tries to avoid grouping
          the same teams together repeatedly and, when possible, assigns judges tables that are close
          to each other.</p>
        <p>One thing I think is especially cool is how a small change can make judging a lot more
          efficient. For example, let’s say I’m judging a batch of five teams and I just finished
          talking to the first team. As soon as I click <strong>Evaluated</strong>, the app can assign
          that team to another judge if they still need more reviews. They don’t have to wait for me
          to finish judging the other four projects.</p>
        <p>I also wanted the app to be reliable, especially since so many people depend on it
          during the hackathon. For example, receiving emails can be a little finicky depending on
          the company a judge works for, so judges can sign in with a personal code they get at check-in.
          Organizers can also export the current state of judging at any point and pick up where they
          left off in Google Sheets if the app goes down.</p>
        <p>As an organizer, I wanted to be able to pull up one screen and immediately see how many
          teams still need to be judged and whether we should move judges from one building to another.</p>
        <a className="block" href="/images/organizer-preview.png" target="_blank" rel="noreferrer">
          Check out the organizer view <span aria-hidden="true">↗</span>
          <img className="mt-2 rounded-lg border border-slate-200" src="/images/organizer-preview.png"
            width="1260" height="750" loading="lazy" alt="Sample dashboard showing review progress across two buildings"/>
        </a>
        <p>If you have any ideas for how to improve the app, I’d love to hear them! Feel free to
          edit and adopt the project on <a href="https://github.com/andrewkni/hackpton-judging" target="_blank" rel="noreferrer">GitHub</a>.</p>
        <p>Thanks so much for testing my app, good luck and have fun!</p>
        <footer className="border-t border-slate-200 pt-4">
          <strong>Andrew Ni</strong>
          <p>Princeton COS ’29 · <a href="https://www.linkedin.com/in/andrew-ni-9aa199321/" target="_blank" rel="noreferrer">LinkedIn</a></p>
          <small className="mt-4 block text-xs!">Thanks to <a href="https://github.com/Kevin-Liu-01/Podium" target="_blank" rel="noreferrer">Podium</a> for the priority framework and the HackPrinceton team for designing the judging process.</small>
        </footer>
      </article>
    </dialog>
  </>;
}
