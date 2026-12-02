<!--
PPT 올리기의 "Claude로 읽기"(ppt_import.claude_proposals)가 Claude 에 보내는 요청문이다. 코드와 따로 고칠 수 있고, 누를 때마다 다시 읽는다.
- "## 키" 줄이 절을 나눈다. 키는 코드가 쓰므로 바꾸지 않는다. 맨 위의 이 설명 상자는 보내지 않는다.
- $이름 은 코드가 채우는 값이다. 글자 $ 를 그대로 보내려면 $$ 로 적는다. 값이 빈 $이름 하나만 있는 줄은 빠진다.
- prompt: 요청문. $label: 그림 이름, $shapes: 새 도형 목록(shape 절을 도형마다 한 줄씩),
  $image: 슬라이드 그림을 만들었으면 image 절(못 만들면 빈 값), $rule: 설치 위치도면 rule.layout 절, 그 밖의 그림이면 rule.other 절.
- shape: 새 도형 한 줄. $i: 번호(0부터), $type: 도형 종류, $name: 도형 이름, $text: 도형 글자, $box: 범위 [x0, y0, x1, y1].
-->
## prompt
스마트공장 사업계획서의 '$label' 그림을 사람이 PowerPoint 에서 고쳤다. 도구가 내보내지 않은, 사람이 새로 그린 도형 목록이다(범위는 그림 좌표 [x0, y0, x1, y1]).
$shapes
$image
$rule
도형마다 하나씩, shape 에 위 번호를 적어 proposals 로 답한다. 한국어 업무 문어체로 짧게 쓴다.

## shape
$i. 종류 $type, 이름 '$name', 글자 '$text', 범위 $box

## image
작업 폴더의 slide.png 가 그 슬라이드 그림이다. 먼저 읽어 도형이 무엇을 뜻하는지 본다.

## rule.layout
설치 위치도는 글자 요소를 더할 수 있다(action add_text, text 에 넣을 글자). 그 밖의 도형(화살표, 표시, 그림)은 도구가 나타낼 수 없으므로 action none 과 그 이유를 적는다.

## rule.other
이 그림은 새 도형을 도구 자료로 나타낼 수 없다. 모두 action none 으로 두고, 사람이 무엇을 바꾸려 한 것인지와 도구의 어느 창에서 고치면 되는지(데이터 수집 구성 창, 설비 정보 창 등)를 reason 에 적는다.
