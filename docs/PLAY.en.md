# Story Mode (入戏)

[简体中文](PLAY.md) · **English** · [Documentation](README.en.md)

Open **入戏** on the bookshelf or in the community workshop. In the editor, use the mask icon to start from a saved chapter. To play without a model, try [Letters from Fog Harbor](#letters-from-fog-harbor).

## Start with a sentence

Open `/play` and select **设定主角**. Pick a portrait and enter a role or occupation. A name, gender, age, personality, skills and personal history are optional. Choose a library portrait, use text, upload an image or ask the model to match a portrait.

Try this in **故事开场**.

> I run a noodle shop by the sea. My daughter came home today for the first time in ten years. She brought a little boy who has no idea who I am.

Enter a goal under **设定** or leave it to the model. Select **开始入戏** to create a cast and rules for the opening act. Free-form play needs a text model. The app draws scenes and weather locally.

### Take a turn

- **Read the opening.** Check **故事缘起** for your role and history. Each character has motives and limits. Accept or refuse an invitation, change locations, type a question or try a suggested action. Switching between simultaneous events costs no turns.
- **Talk to someone.** In an open story, select **交谈** next to one or two people who are present. They answer in the order you select them. The second hears the first. Each receives their own profile, relevant background and up to eight recent exchanges they witnessed on this route. Both replies are saved together. Select **已选中** to deselect someone.
- **Act freely.** Send an action to advance a turn. Characters can refuse or negotiate. Select a name in **人物关系** to inspect a profile. The journal (**手记**) lists people and clues in discovery order. Updates to an existing clue stay in place.
- **Play a challenge.** Include a win and loss condition in your opening. For example, pay off the noodle shop's debt before it runs out of cash. The model chooses the rules at the start of the act. Open stories have no score.
- **Read the gauges.** Reach the target on the first gauge to win. Hit the floor on the second to lose, even if both conditions occur together. The third unlocks a one-time opportunity you can save for later. Buttons preview changes and warn you when a choice would end the challenge.
- **End an act.** There is no default turn cap. After your first action, choose **收束** to request an ending. Set a limit of three to eight actions under **设定** to end an act at a specific point. A challenge can end earlier if you win or lose.

### Revisit a choice

Text appears as it streams in. Controls return after validation and saving. You can stop waiting and keep your input. Repeating a saved action from the same scene can replay its outcome if your profile and private chats have not changed. Select **回看** or a previous action above the input box.

Open **剧情图** to see the active route highlighted, rounded endpoints for endings and dashed links to later acts. Select a scene and choose **回到这里** to go back. Use **当前** to find your current scene and **全图** for the whole story. Unexplored choices are generated only when played. Separate stories with the same title stay separate.

In browsers with Web Crypto, repeating a standalone opening with no custom profile, title, objective or turn cap can find a matching free-length story among the latest 100 saves. Replay it from the prologue or start a new run.

## The phone and relationships

Open **手机** during free-form play. Characters join your contacts as they appear and remain there after leaving the scene.

| View | What you can do |
| --- | --- |
| **角色** · Profile | Choose **编辑人设** to change future dialogue, actions and sequels. Earlier text stays intact. A portrait change alone preserves replay results. Library choices travel with your save. Uploads stay local. Select an attribute to see what last changed it. Your popularity reflects average trust among people you have met. |
| **通讯录** · Contacts | In **档案**, see what you have learned about someone's identity, motives and interactions. Select **发消息** for a private conversation. Chats use the model and cost no turns. They can affect trust or lead to promises, requests and warnings. Characters may reach out first as the story advances. |
| **道具** · Items | Choose an item and a recipient, then confirm the gift in chat. You can offer one gift per person per scene. Accepted items leave your inventory. You keep declined gifts. Incoming gifts go straight into your bag. |
| **跟进主线** · Follow up | Copy a suggestion into the main action box, edit it and send it. At an ending, **续演跟进** fills in the next act's objective. |

**本幕目标** shows success conditions, stakes and side quests. **成就册** records achievements on the current route. Completing a side quest unlocks **言出必行**. [See the scene](screenshots/play-story.png) · [See the portrait picker](screenshots/play-avatar.png)

## Letters from Fog Harbor

Open `/play/harbor` or select **进入雾港**. In the first chapter you play Lin Yao. Three actions lead to six possible endings. Click or press Space to advance dialogue. Press Esc to put away an item or open the menu.

1. In the duty room, listen to the child, open the letter or use the radio to call Zhou. Check your journal for clues.
2. On the radio, change channels and check who can hear you before transmitting. After listening to the child, you can put your name on the line as a guarantor. Putting down the microphone costs no action.
3. Set the beacon to the west breakwater, the east breakwater or off. Select a locked switch to learn which signal or permission you lack. Confirm your choice.
4. Read the last line to reveal the ending. **夜航记录** explains what led there. Revisit a branch through **剧情图** or continue in a new act.

Before starting you can require Zhou's approval to change the beacon. With a configured model, AI play is enabled by default. Typed actions map to available choices. Listening and opening the letter take effect immediately. Transmitting and changing the light require confirmation. All six endings are available through direct interaction with AI off. Offline play still uses the local server to save progress.

[Stage and ambient sound](../frontend/src/features/play/harbor/) · [Art direction and prompts in Chinese](PLAY-ART.md)

## From a chapter to another act

Select a chapter and starting sentence, create a protagonist and optionally set an objective. Use **摘录** on any branch to collect passages in a draft. If you started from a novel, **送回本章** previews the insertion point in the editor. Only **确认插入并保存** saves the change to your manuscript. If the original has changed, you can copy the passage instead.

Choose **续演下一幕** at an ending to create a new save with the people, items and consequences from that route. Moving around the original story later leaves the sequel connected to the ending you chose.

## How it works

The routes are `/play` and `/play/:id`. The [frontend](../frontend/src/features/play/) uses Vue Flow. [Domain rules](../domain/play/) handle scripts and branches. [Application services](../application/play/) use the active model, the generation stream and the SQLite write queue. The prompt nodes are `play-narration`, `play-dialogue`, `play-intent` and `play-closeup`. No separate image service or agent scheduler is required.

### API and saves

Under `/api/v1/play`, the endpoints `POST /runs`, `POST /runs/{id}` and `POST /runs/{id}/sequel` accept `?stream=true`. Only a `saved` event confirms persistence. A `preview` carries temporary text and framing. A `failure` includes a status code. After an interrupted connection, read the save to confirm progress. `GET /runs/{id}/storyline` returns public node summaries and connections for related acts.

Each act is a tree in the local SQLite table `play_runs`. It includes the opening snapshot, text, actions, clues, excerpt pointers and current node. Later manuscript edits leave this snapshot intact. Request IDs deduplicate submissions and version checks prevent stale pages from overwriting progress. The library lists the latest 100 runs. Each act supports up to 200 nodes and remains readable at capacity.

Replay requires the same act, parent and operation. Scripted actions match by action ID. Free-form actions also match the profile version, chat state and trimmed action text, including any target event or speaker. Closing an act and taking an ordinary action are separate operations. Revisiting a node saves the cursor without creating a node or calling the model.

### Context and generation

- **Chapter openings.** The client reads the chapter for sentence selection. The server takes up to 4,000 Unicode characters ending at the selected sentence. Only unresolved, active hints quoted verbatim in that excerpt qualify, with a maximum of four in reading order. Later plot plans stay out of the opening. Playing leaves the book's text, foreshadowing and character memories intact.
- **Scripted play.** The model can match an intent against available actions. Scene descriptions use the current scene. A selected fixed action still follows its scripted rules if the response is invalid.
- **Free-form play.** The model receives the premise, profile, goal, cast and events and clues on this branch. The protagonist's personal history informs narration. It is omitted from the profile used for private chats. Review the result before importing it into a chapter.
- **Context size.** Stable instructions and source text come first to support provider prefix caching. Later actions include the prologue, the last three full experiences, up to ten earlier summaries, private knowledge for up to twelve people, up to twenty-four items or agreements and pending threads. New actions still need generation. Cache hits and billing depend on the provider.
- **Retries.** The wait budget for a free-form turn is 70 seconds. A first stream with no content for 22 seconds triggers a retry. Invalid structure, missed final payoffs and no response share one retry. Providers may bill for requests already sent. Complete parseable prose can be kept while missing data is filled in. Ending revisions preserve the action, outcome and trust changes. A failed turn leaves the previous progress intact.

### Character memory and consequences

The opening's `spec.cast` holds each core character's relationships, personality, long-term motives, voice and limits for the act. A sequel passes the cast to the model again. Each branch updates `backstage.minds` by name, with up to twelve people and four distinct witnessed moments per person. Empty fields preserve earlier values. The shared narration request can still confuse who knows what.

The server keeps private motives, world rules and pending consequences. The client receives the public situation and past events. For challenges, fixed actions use the displayed deltas. The model proposes changes for free actions. [The runtime](../domain/play/runtime.py) checks attribute names, bounds values and resolves outcomes and special opportunities. Trust influences the next turn's behavior.

Each branch has its own `ForeshadowingRegistry`. The story can add up to two threads per turn with four pending at once. The allowance falls near the turn limit. Setups need evidence in the prose and can come due one to eight actions later. Interacting with a clue gives it priority. A due reminder alone leaves the thread open.

Payoffs require textual evidence. The server checks quoted passages and remembers the six most recent payoffs to reduce repetition. It cannot judge literary quality. Missing payoffs can trigger an ending revision. If validation still fails, the last saved state stands.

## Verification

From the repository root with the Python environment active, run the following checks.

```sh
python -m pytest -q tests/unit/test_story_play.py tests/unit/test_play_progression.py
node frontend/scripts/test-play-portraits.mjs
npm --prefix frontend run build
```

The backend tests use temporary databases and fixed model responses. They cover branching, replay, chapter excerpts, challenge outcomes, foreshadowing, ending revisions and retries. The frontend checks cover portrait assets, selection and legacy saves.
